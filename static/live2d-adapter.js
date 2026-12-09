/**
 * Pluggable Live2D + Interactive SVG Character Stage Adapter
 *
 * Interface contract for any Character JSON:
 * {
 *   id, name, theme: { accent, hairColor, eyeColor },
 *   live2d: {
 *     renderer: "live2d" | "svg-maid",
 *     modelUrl: "/models/furina/furina.model3.json",
 *     scale: 0.25, offsetX: 0, offsetY: 0,
 *     emotionMap: {
 *       idle: { expression: "", motion: "Idle" },
 *       happy: { expression: "smile", motion: "TapBody" }, ...
 *     }
 *   }
 * }
 */

const CDN_SCRIPTS = [
  "https://cubism.live2d.com/sdk-web/cubismcore/live2dcubismcore.min.js",
  "https://cdn.jsdelivr.net/gh/dylanNew/live2d/webgl/Live2D/lib/live2d.min.js",
  "https://cdn.jsdelivr.net/npm/pixi.js@6.5.10/dist/browser/pixi.min.js",
  "https://cdn.jsdelivr.net/npm/pixi-live2d-display@0.4.0/dist/index.min.js",
];

function loadScriptOnce(src) {
  return new Promise((resolve, reject) => {
    if (document.querySelector(`script[src="${src}"]`)) return resolve();
    const s = document.createElement("script");
    s.src = src;
    s.async = false;
    s.onload = resolve;
    s.onerror = () => reject(new Error(`Failed to load ${src}`));
    document.head.appendChild(s);
  });
}

export class CharacterStageAdapter {
  constructor(containerEl, badgeEl) {
    this.container = containerEl;
    this.badgeEl = badgeEl;
    this.character = null;
    this.currentEmotion = "idle";
    this.pixiApp = null;
    this.live2dModel = null;
    this.mode = "svg"; // "live2d" | "svg"
    this._blinkTimer = null;
    this._mouseHandler = null;
  }

  async mount(character) {
    this.destroy();
    this.character = character;
    const cfg = character.live2d || {};

    if (cfg.modelUrl && cfg.modelUrl.trim()) {
      const ok = await this._tryMountLive2D(character);
      if (ok) return;
    }
    this._mountInteractiveSVG(character);
  }

  async _tryMountLive2D(character) {
    const cfg = character.live2d || {};
    this.badgeEl.textContent = "載入 Live2D 模型中...";
    try {
      for (const src of CDN_SCRIPTS) {
        await loadScriptOnce(src);
      }
      if (!window.PIXI || !window.PIXI.live2d) {
        throw new Error("PIXI.live2d runtime unavailable");
      }

      const canvas = document.createElement("canvas");
      this.container.innerHTML = "";
      this.container.appendChild(canvas);

      const width = this.container.clientWidth || 320;
      const height = this.container.clientHeight || 360;

      this.pixiApp = new window.PIXI.Application({
        view: canvas,
        width,
        height,
        transparent: true,
        autoStart: true,
        antialias: true,
      });

      const model = await window.PIXI.live2d.Live2DModel.from(cfg.modelUrl);
      this.live2dModel = model;

      // Auto-fit to stage, then apply user's relative multiplier (default 1.0)
      const fitScale = Math.min(width / model.width, height / model.height) * 0.96;
      const mult = Number(cfg.scale) > 0 ? Number(cfg.scale) : 1.0;
      model.scale.set(fitScale * mult);
      model.anchor.set(0.5, 0.5);
      model.x = width / 2 + (Number(cfg.offsetX) || 0);
      model.y = height / 2 + (Number(cfg.offsetY) || 20);

      // Cursor eye-tracking for Live2D
      this._mouseHandler = (e) => {
        if (!this.live2dModel) return;
        const rect = canvas.getBoundingClientRect();
        this.live2dModel.focus(e.clientX - rect.left, e.clientY - rect.top);
      };
      window.addEventListener("mousemove", this._mouseHandler);

      model.on("hit", (hitAreas) => {
        if (hitAreas.includes("head") || hitAreas.includes("Head")) {
          this.setEmotion("shy");
        } else {
          this.setEmotion("happy");
        }
      });

      this.pixiApp.stage.addChild(model);
      this.mode = "live2d";
      this.badgeEl.textContent = "Live2D WebGL 已掛載";
      this.setEmotion(this.currentEmotion);
      return true;
    } catch (err) {
      console.warn("[Live2D Adapter] Falling back to SVG avatar:", err);
      this.badgeEl.textContent = "Live2D 載入失敗 → 互動立繪";
      return false;
    }
  }

  _mountInteractiveSVG(character) {
    this.mode = "svg";
    const theme = character.theme || {};
    const accent = theme.accent || "#ff7eb6";
    const hair = theme.hairColor || "#2b2d42";
    const eye = theme.eyeColor || "#ff5d8f";
    const hasModelSlot = character.live2d && character.live2d.renderer === "live2d";

    this.badgeEl.textContent = hasModelSlot
      ? "待掛載 Live2D（目前顯示預覽立繪）"
      : "女僕醬・互動立繪引擎";

    this.container.innerHTML = `
      <svg id="maid-svg" viewBox="0 0 320 380" xmlns="http://www.w3.org/2000/svg">
        <defs>
          <radialGradient id="bgGlow" cx="50%" cy="42%" r="48%">
            <stop offset="0%" stop-color="${accent}" stop-opacity="0.28"/>
            <stop offset="100%" stop-color="${accent}" stop-opacity="0"/>
          </radialGradient>
          <linearGradient id="dressGrad" x1="0%" y1="0%" x2="0%" y2="100%">
            <stop offset="0%" stop-color="#1e2235"/>
            <stop offset="100%" stop-color="#111420"/>
          </linearGradient>
        </defs>

        <circle cx="160" cy="175" r="135" fill="url(#bgGlow)"/>

        <g class="avatar-float">
          <!-- Back Hair -->
          <path d="M88 125 C72 195, 76 268, 92 318 L228 318 C244 268, 248 195, 232 125 Z" fill="${hair}"/>
          <!-- Side Twin-tail / Locks -->
          <path d="M86 142 C60 165, 58 228, 76 270 C92 240, 96 196, 102 162 Z" fill="${hair}" opacity="0.92"/>
          <path d="M234 142 C260 165, 262 228, 244 270 C228 240, 224 196, 218 162 Z" fill="${hair}" opacity="0.92"/>

          <!-- Maid Headdress -->
          <path d="M98 102 Q160 66 222 102 Q205 114 160 110 Q115 114 98 102 Z" fill="#f8fafc" stroke="${accent}" stroke-width="2"/>
          <circle cx="115" cy="96" r="5" fill="${accent}"/>
          <circle cx="205" cy="96" r="5" fill="${accent}"/>

          <!-- Maid Outfit & Apron -->
          <path d="M108 265 Q160 245 212 265 L235 370 L85 370 Z" fill="url(#dressGrad)"/>
          <path d="M126 272 L194 272 L205 370 L115 370 Z" fill="#f8fafc" opacity="0.95"/>
          <!-- Ribbon -->
          <path d="M160 278 L138 266 L142 292 Z" fill="${accent}"/>
          <path d="M160 278 L182 266 L178 292 Z" fill="${accent}"/>
          <circle cx="160" cy="278" r="6" fill="#fff"/>

          <!-- Neck & Face -->
          <rect x="148" y="226" width="24" height="32" rx="10" fill="#fde2d2"/>
          <path d="M108 148 C108 105, 212 105, 212 148 C212 204, 188 238, 160 240 C132 238, 108 204, 108 148 Z" fill="#ffece0"/>

          <!-- Blush -->
          <ellipse id="blush-l" cx="126" cy="196" rx="12" ry="6" fill="#ff6b9d" opacity="0.3"/>
          <ellipse id="blush-r" cx="194" cy="196" rx="12" ry="6" fill="#ff6b9d" opacity="0.3"/>

          <!-- Eyes Group -->
          <g id="eyes-group">
            <!-- Left Eye -->
            <ellipse cx="136" cy="176" rx="12" ry="14" fill="#ffffff"/>
            <g class="pupil" data-cx="136" data-cy="177">
              <circle cx="136" cy="177" r="8.5" fill="${eye}"/>
              <circle cx="136" cy="178" r="4.5" fill="#1b1b2f"/>
              <circle cx="133" cy="173" r="2.6" fill="#ffffff"/>
            </g>
            <path id="eyelid-l" d="M122 169 Q136 158 150 169" fill="none" stroke="#222" stroke-width="3" stroke-linecap="round"/>

            <!-- Right Eye -->
            <ellipse cx="184" cy="176" rx="12" ry="14" fill="#ffffff"/>
            <g class="pupil" data-cx="184" data-cy="177">
              <circle cx="184" cy="177" r="8.5" fill="${eye}"/>
              <circle cx="184" cy="178" r="4.5" fill="#1b1b2f"/>
              <circle cx="181" cy="173" r="2.6" fill="#ffffff"/>
            </g>
            <path id="eyelid-r" d="M170 169 Q184 158 198 169" fill="none" stroke="#222" stroke-width="3" stroke-linecap="round"/>
          </g>

          <!-- Eyebrows -->
          <path id="brow-l" d="M124 154 Q136 149 148 154" fill="none" stroke="${hair}" stroke-width="2.6" stroke-linecap="round"/>
          <path id="brow-r" d="M172 154 Q184 149 196 154" fill="none" stroke="${hair}" stroke-width="2.6" stroke-linecap="round"/>

          <!-- Mouth -->
          <path id="mouth" d="M152 212 Q160 218 168 212" fill="none" stroke="#c96b78" stroke-width="2.6" stroke-linecap="round"/>

          <!-- Front Bangs -->
          <path d="M104 145 C106 96, 214 96, 216 145 C205 126, 192 124, 184 144 C174 124, 152 122, 140 144 C128 124, 114 128, 104 145 Z" fill="${hair}"/>
        </g>
      </svg>
    `;

    // Eye tracking
    this._mouseHandler = (e) => {
      const svg = this.container.querySelector("#maid-svg");
      if (!svg) return;
      const rect = svg.getBoundingClientRect();
      const nx = Math.max(-1, Math.min(1, ((e.clientX - rect.left) / rect.width - 0.5) * 2));
      const ny = Math.max(-1, Math.min(1, ((e.clientY - rect.top) / rect.height - 0.5) * 2));
      svg.querySelectorAll(".pupil").forEach((p) => {
        p.setAttribute("transform", `translate(${(nx * 3.2).toFixed(1)}, ${(ny * 2.4).toFixed(1)})`);
      });
    };
    window.addEventListener("mousemove", this._mouseHandler);

    // Natural blinking
    this._blinkTimer = setInterval(() => {
      const eyes = this.container.querySelector("#eyes-group");
      if (!eyes) return;
      eyes.style.transformOrigin = "160px 176px";
      eyes.style.transform = "scaleY(0.12)";
      setTimeout(() => {
        if (eyes) eyes.style.transform = "scaleY(1)";
      }, 130);
    }, 4200);

    this.setEmotion(this.currentEmotion);
  }

  setEmotion(emotion = "idle") {
    this.currentEmotion = emotion;

    if (this.mode === "live2d" && this.live2dModel) {
      const map = (this.character?.live2d?.emotionMap || {})[emotion] || {};
      try {
        if (map.expression) this.live2dModel.expression(map.expression);
        if (map.motion) this.live2dModel.motion(map.motion);
      } catch (e) {
        console.warn("[Live2D] Emotion trigger skipped:", e);
      }
      return;
    }

    // SVG expression mapping
    const browL = this.container.querySelector("#brow-l");
    const browR = this.container.querySelector("#brow-r");
    const mouth = this.container.querySelector("#mouth");
    const blushL = this.container.querySelector("#blush-l");
    const blushR = this.container.querySelector("#blush-r");
    if (!mouth || !browL || !browR) return;

    const presets = {
      idle: {
        bl: "M124 154 Q136 149 148 154",
        br: "M172 154 Q184 149 196 154",
        m: "M152 212 Q160 218 168 212",
        blush: 0.28,
      },
      happy: {
        bl: "M124 150 Q136 143 148 150",
        br: "M172 150 Q184 143 196 150",
        m: "M148 209 Q160 225 172 209",
        blush: 0.5,
      },
      smug: {
        bl: "M124 152 Q136 146 148 156",
        br: "M172 156 Q184 146 196 152",
        m: "M150 214 Q161 218 172 208",
        blush: 0.32,
      },
      annoyed: {
        bl: "M124 149 L148 158",
        br: "M172 158 L196 149",
        m: "M151 217 Q160 211 169 217",
        blush: 0.18,
      },
      shy: {
        bl: "M124 156 Q136 150 148 150",
        br: "M172 150 Q184 150 196 156",
        m: "M155 214 Q160 211 165 214",
        blush: 0.78,
      },
      serious: {
        bl: "M124 153 L148 155",
        br: "M172 155 L196 153",
        m: "M152 214 L168 214",
        blush: 0.12,
      },
    };

    const p = presets[emotion] || presets.idle;
    browL.setAttribute("d", p.bl);
    browR.setAttribute("d", p.br);
    mouth.setAttribute("d", p.m);
    if (blushL) blushL.setAttribute("opacity", String(p.blush));
    if (blushR) blushR.setAttribute("opacity", String(p.blush));
  }

  destroy() {
    if (this._blinkTimer) {
      clearInterval(this._blinkTimer);
      this._blinkTimer = null;
    }
    if (this._mouseHandler) {
      window.removeEventListener("mousemove", this._mouseHandler);
      this._mouseHandler = null;
    }
    if (this.pixiApp) {
      this.pixiApp.destroy(true, { children: true });
      this.pixiApp = null;
      this.live2dModel = null;
    }
  }
}
