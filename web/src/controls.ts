import type { ColorMode } from "./colormap";
import type { Manifest, TimeOfDay } from "./types";

export interface ControlsState {
  regionId: string;
  time: TimeOfDay;
  colorMode: ColorMode;
}

export interface ControlsHandlers {
  onChange: (next: ControlsState) => void;
}

/** Wires up the region dropdown and AM/PM toggle in the DOM. */
export function initControls(
  manifest: Manifest,
  initial: ControlsState,
  { onChange }: ControlsHandlers,
): void {
  const state: ControlsState = { ...initial };

  const select = document.querySelector<HTMLSelectElement>("#region-select");
  if (!select) throw new Error("#region-select not found");

  select.innerHTML = "";
  for (const region of manifest.regions) {
    const opt = document.createElement("option");
    opt.value = region.id;
    opt.textContent = region.label;
    if (region.id === state.regionId) opt.selected = true;
    select.append(opt);
  }
  select.addEventListener("change", () => {
    state.regionId = select.value;
    onChange({ ...state });
  });

  bindToggleGroup<TimeOfDay>(
    ".toggle[data-group='time'] button",
    "time",
    state.time,
    (next) => {
      state.time = next;
      onChange({ ...state });
    },
  );
  bindToggleGroup<ColorMode>(
    ".toggle[data-group='color'] button",
    "color",
    state.colorMode,
    (next) => {
      state.colorMode = next;
      onChange({ ...state });
    },
  );
}

function bindToggleGroup<T extends string>(
  selector: string,
  dataAttr: string,
  initial: T,
  onPick: (value: T) => void,
): void {
  const buttons = document.querySelectorAll<HTMLButtonElement>(selector);
  const setActive = (value: T) => {
    buttons.forEach((b) => {
      const active = b.dataset[dataAttr] === value;
      b.classList.toggle("active", active);
      b.setAttribute("aria-checked", String(active));
    });
  };
  setActive(initial);
  let current = initial;
  buttons.forEach((btn) => {
    btn.addEventListener("click", () => {
      const next = btn.dataset[dataAttr] as T | undefined;
      if (!next || next === current) return;
      current = next;
      setActive(next);
      onPick(next);
    });
  });
}
