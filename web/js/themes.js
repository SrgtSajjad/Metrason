const STORAGE_KEY = "metrason.theme";

export class ThemeManager {
  constructor() {
    this.themes = [];
    this.active = null;
  }

  async load(url = "themes.json") {
    const resp = await fetch(url);
    if (!resp.ok) {
      throw new Error(`Failed to load ${url}: ${resp.status}`);
    }
    const data = await resp.json();
    this.themes = data.themes || [];
    const saved = localStorage.getItem(STORAGE_KEY);
    const chosen =
      this.themes.find((t) => t.id === saved) ||
      this.themes.find((t) => t.id === data.default) ||
      this.themes[0];
    if (chosen) {
      this.apply(chosen.id);
    }
    return this.themes;
  }

  populateSelect(selectEl) {
    selectEl.innerHTML = "";
    for (const theme of this.themes) {
      const opt = document.createElement("option");
      opt.value = theme.id;
      opt.textContent = theme.name;
      if (this.active && theme.id === this.active.id) {
        opt.selected = true;
      }
      selectEl.appendChild(opt);
    }
  }

  apply(themeId) {
    const theme = this.themes.find((t) => t.id === themeId);
    if (!theme) return null;
    this.active = theme;
    localStorage.setItem(STORAGE_KEY, theme.id);
    const root = document.documentElement;
    for (const [key, val] of Object.entries(theme.css || {})) {
      root.style.setProperty(key, val);
    }
    return theme;
  }
}
