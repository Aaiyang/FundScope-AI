<script setup>
defineProps({
  show: { type: Boolean, default: false },
  title: { type: String, required: true },
  eyebrow: { type: String, default: 'FORM' },
  wide: { type: Boolean, default: false },
})

defineEmits(['close'])
</script>

<template>
  <Teleport to="body">
    <div v-if="show" class="modal-backdrop" @click.self="$emit('close')">
      <section class="modal-card" :class="{ wide }" role="dialog" aria-modal="true" :aria-label="title">
        <header class="modal-head">
          <div>
            <p class="card-label">{{ eyebrow }}</p>
            <h3>{{ title }}</h3>
          </div>
          <button class="modal-close" type="button" aria-label="关闭弹窗" @click="$emit('close')">×</button>
        </header>
        <div class="modal-body">
          <slot />
        </div>
      </section>
    </div>
  </Teleport>
</template>
