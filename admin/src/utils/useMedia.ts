import { onMounted, onUnmounted, ref } from "vue";

export function useIsMobile(maxWidth = 768) {
  const isMobile = ref(false);
  let mql: MediaQueryList | null = null;
  const update = () => {
    isMobile.value = mql ? mql.matches : false;
  };
  onMounted(() => {
    if (typeof window !== "undefined" && typeof window.matchMedia === "function") {
      mql = window.matchMedia(`(max-width: ${maxWidth}px)`);
      isMobile.value = mql.matches;
      mql.addEventListener?.("change", update);
    }
  });
  onUnmounted(() => {
    mql?.removeEventListener?.("change", update);
  });
  return isMobile;
}
