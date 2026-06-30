<script setup>
import { computed } from 'vue'

const props = defineProps({
  content: {
    type: String,
    default: '',
  },
})

function splitRow(line) {
  const trimmed = line.trim().replace(/^\|/, '').replace(/\|$/, '')
  return trimmed.split('|').map((cell) => cell.trim())
}

function isTableSeparator(line) {
  const cells = splitRow(line)
  return cells.length > 1 && cells.every((cell) => /^:?-{3,}:?$/.test(cell.trim()))
}

function isTableLine(line) {
  return /^\s*\|.*\|\s*$/.test(line)
}

function parseInline(text) {
  const parts = []
  const regex = /\*\*(.+?)\*\*/g
  let cursor = 0
  let match
  while ((match = regex.exec(text))) {
    if (match.index > cursor) {
      parts.push({ type: 'text', text: text.slice(cursor, match.index) })
    }
    parts.push({ type: 'strong', text: match[1] })
    cursor = match.index + match[0].length
  }
  if (cursor < text.length) {
    parts.push({ type: 'text', text: text.slice(cursor) })
  }
  return parts.length ? parts : [{ type: 'text', text }]
}

function buildTextBlocks(lines) {
  const blocks = []
  let paragraph = []
  let listItems = []

  const flushParagraph = () => {
    if (paragraph.length) {
      blocks.push({ type: 'paragraph', text: paragraph.join('\n') })
      paragraph = []
    }
  }
  const flushList = () => {
    if (listItems.length) {
      blocks.push({ type: 'list', items: listItems })
      listItems = []
    }
  }

  for (const rawLine of lines) {
    const line = rawLine.trim()
    if (!line) {
      flushParagraph()
      flushList()
      continue
    }
    const heading = line.match(/^(#{1,4})\s+(.+)$/)
    if (heading) {
      flushParagraph()
      flushList()
      blocks.push({ type: 'heading', level: heading[1].length, text: heading[2] })
      continue
    }
    const list = line.match(/^[-*]\s+(.+)$/)
    if (list) {
      flushParagraph()
      listItems.push(list[1])
      continue
    }
    const orderedList = line.match(/^\d+[.、]\s+(.+)$/)
    if (orderedList) {
      flushParagraph()
      listItems.push(orderedList[1])
      continue
    }
    flushList()
    paragraph.push(rawLine)
  }
  flushParagraph()
  flushList()
  return blocks
}

function parseMarkdownTables(markdown) {
  const lines = markdown.split(/\r?\n/)
  const blocks = []
  let textBuffer = []
  let index = 0

  const flushText = () => {
    if (!textBuffer.length) return
    blocks.push(...buildTextBlocks(textBuffer))
    textBuffer = []
  }

  while (index < lines.length) {
    const line = lines[index]
    if (isTableLine(line) && index + 1 < lines.length && isTableSeparator(lines[index + 1])) {
      flushText()
      const headers = splitRow(line)
      index += 2
      const rows = []
      while (index < lines.length && isTableLine(lines[index])) {
        const cells = splitRow(lines[index])
        if (cells.length === headers.length) rows.push(cells)
        index += 1
      }
      blocks.push({ type: 'table', headers, rows })
      continue
    }
    textBuffer.push(line)
    index += 1
  }
  flushText()
  return blocks
}

const blocks = computed(() => parseMarkdownTables(props.content || ''))
</script>

<template>
  <div class="rich-message">
    <template v-for="(block, blockIndex) in blocks" :key="blockIndex">
      <component
        :is="`h${Math.min(block.level + 2, 6)}`"
        v-if="block.type === 'heading'"
        class="rich-heading"
      >
        <template v-for="(part, partIndex) in parseInline(block.text)" :key="partIndex">
          <strong v-if="part.type === 'strong'">{{ part.text }}</strong>
          <span v-else>{{ part.text }}</span>
        </template>
      </component>

      <p v-else-if="block.type === 'paragraph'" class="rich-paragraph">
        <template v-for="(part, partIndex) in parseInline(block.text)" :key="partIndex">
          <strong v-if="part.type === 'strong'">{{ part.text }}</strong>
          <span v-else>{{ part.text }}</span>
        </template>
      </p>

      <ul v-else-if="block.type === 'list'" class="rich-list">
        <li v-for="(item, itemIndex) in block.items" :key="itemIndex">
          <template v-for="(part, partIndex) in parseInline(item)" :key="partIndex">
            <strong v-if="part.type === 'strong'">{{ part.text }}</strong>
            <span v-else>{{ part.text }}</span>
          </template>
        </li>
      </ul>

      <div v-else-if="block.type === 'table'" class="rich-table-wrap">
        <table class="rich-table">
          <thead>
            <tr>
              <th v-for="header in block.headers" :key="header">
                <template v-for="(part, partIndex) in parseInline(header)" :key="partIndex">
                  <strong v-if="part.type === 'strong'">{{ part.text }}</strong>
                  <span v-else>{{ part.text }}</span>
                </template>
              </th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(row, rowIndex) in block.rows" :key="rowIndex">
              <td v-for="(cell, cellIndex) in row" :key="`${rowIndex}-${cellIndex}`">
                <template v-for="(part, partIndex) in parseInline(cell)" :key="partIndex">
                  <strong v-if="part.type === 'strong'">{{ part.text }}</strong>
                  <span v-else>{{ part.text }}</span>
                </template>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>
  </div>
</template>
