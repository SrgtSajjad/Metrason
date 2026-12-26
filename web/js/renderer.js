/**
 * Themeable HTML5 Canvas renderer matching Metrason's meadow/brick/paper-hat aesthetic.
 */
export class BoardRenderer {
  constructor(canvas) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");
    this.theme = null;
    this.state = null;
    this.hoverSlot = null;
    this.hoverCapId = null;
    this.attachCapMode = false;
    this.humanCanAct = false;
    this.layout = null;
    this._images = {};
    this._tintedCaps = {};
    this._assetToken = 0;
    this._clouds = [
      { x: 0.14, y: 0.28, s: 1.05 },
      { x: 0.34, y: 0.42, s: 0.8 },
      { x: 0.56, y: 0.22, s: 0.9 },
      { x: 0.77, y: 0.32, s: 1.15 },
      { x: 0.91, y: 0.45, s: 0.7 },
    ];
  }

  setTheme(theme) {
    this.theme = theme;
    this._images = {};
    this._tintedCaps = {};
    this._loadThemeAssets(theme);
    this.render();
  }

  _loadThemeAssets(theme) {
    const token = ++this._assetToken;
    const assets = theme && theme.assets;
    if (!assets) return;

    const keys = [
      "horizonBg",
      "groundBg",
      "brickOrange",
      "brickRose",
      "capSprite",
      "capSpriteOrange",
      "capSpriteRose",
    ];
    for (const key of keys) {
      const url = assets[key];
      if (!url) continue;
      const img = new Image();
      img.onload = () => {
        if (token !== this._assetToken) return;
        this._images[key] = img;
        if (key === "capSprite" && !assets.capSpriteOrange && !assets.capSpriteRose) {
          this._buildTintedCaps(img, assets);
        }
        this.render();
      };
      img.src = url;
    }
  }

  _buildTintedCaps(img, assets) {
    const tints = {
      0: assets.capTintOrange || "rgba(245, 130, 32, 0.36)",
      1: assets.capTintRose || "rgba(224, 90, 135, 0.36)",
    };
    for (const [owner, color] of Object.entries(tints)) {
      const off = document.createElement("canvas");
      off.width = img.naturalWidth || img.width;
      off.height = img.naturalHeight || img.height;
      const octx = off.getContext("2d");
      octx.drawImage(img, 0, 0);
      octx.globalCompositeOperation = "source-atop";
      octx.fillStyle = color;
      octx.fillRect(0, 0, off.width, off.height);
      octx.globalCompositeOperation = "source-over";
      this._tintedCaps[owner] = off;
    }
  }

  setState(state, { attachCapMode = false, humanCanAct = false } = {}) {
    this.state = state;
    this.attachCapMode = attachCapMode;
    this.humanCanAct = humanCanAct;
    this._computeLayout();
    this.render();
  }

  setHover(hit) {
    const nextSlot = hit && hit.type === "slot" ? { row: hit.row, col: hit.col } : null;
    const nextCap = hit && hit.type === "cap" ? hit.cap_id : null;
    const sameSlot =
      (this.hoverSlot === null && nextSlot === null) ||
      (this.hoverSlot &&
        nextSlot &&
        this.hoverSlot.row === nextSlot.row &&
        this.hoverSlot.col === nextSlot.col);
    if (sameSlot && this.hoverCapId === nextCap) return;
    this.hoverSlot = nextSlot;
    this.hoverCapId = nextCap;
    this.render();
  }

  _computeLayout() {
    if (!this.state) return;
    const w = this.canvas.width;
    const h = this.canvas.height;
    const span = this.state.span;
    const groundY = Math.round(h * 0.85);
    const usableW = w * 0.84;
    const usableH = groundY - h * 0.1;
    const maxBrickW = usableW / span;
    const maxBrickH = usableH / span;
    // Match the 81x27 (3:1) sprite brick ratio cleanly.
    const brickW = Math.min(maxBrickW, maxBrickH * 3.0);
    const brickH = Math.min(maxBrickH, brickW / 3.0);
    const boardW = span * brickW;
    const startX = (w - boardW) / 2;
    this.layout = { w, h, span, groundY, brickW, brickH, boardW, startX };
  }

  brickRect(row, col) {
    const L = this.layout;
    const x = L.startX + (col + row * 0.5) * L.brickW;
    const y = L.groundY - (row + 1) * L.brickH;
    return { x, y, w: L.brickW, h: L.brickH };
  }

  fringeCapCenter(row, side) {
    const L = this.layout;
    const y = L.groundY - (row + 1) * L.brickH;
    const margin = Math.max(L.brickW * 0.85, 58);
    const x = side === "left" ? Math.max(46, L.startX - margin * 0.75) : Math.min(L.w - 46, L.startX + L.boardW + margin * 0.75);
    return { x, y };
  }

  hitTest(clientX, clientY) {
    if (!this.state || !this.layout) return null;
    const rect = this.canvas.getBoundingClientRect();
    const scaleX = this.canvas.width / rect.width;
    const scaleY = this.canvas.height / rect.height;
    const cx = (clientX - rect.left) * scaleX;
    const cy = (clientY - rect.top) * scaleY;

    // 1. Check retrievable ON_WALL caps first (so clicking cap top retrieves it).
    const turn = this.state.turn;
    const legalRetrieveIds = new Set(
      this.state.legal_actions
        .filter((a) => a.action_type === "RETRIEVE_CAP")
        .map((a) => a.cap_id)
    );
    for (const cap of this.state.caps) {
      if (cap.location === "ON_WALL" && cap.owner === turn && legalRetrieveIds.has(cap.cap_id)) {
        const br = this.brickRect(cap.row, cap.col);
        const capH = br.h * 0.95;
        if (cx >= br.x - 4 && cx <= br.x + br.w + 4 && cy >= br.y - capH && cy <= br.y + br.h * 0.35) {
          return { type: "cap", cap_id: cap.cap_id };
        }
      }
    }

    // 2. Check legal brick placement slots.
    const desiredType = this.attachCapMode ? "PLACE_BRICK_WITH_CAP" : "PLACE_BRICK";
    const legalSlots = this.state.legal_actions.filter((a) => a.action_type === desiredType);
    for (const act of legalSlots) {
      const br = this.brickRect(act.row, act.col);
      if (cx >= br.x && cx <= br.x + br.w && cy >= br.y && cy <= br.y + br.h) {
        return { type: "slot", row: act.row, col: act.col };
      }
    }
    return null;
  }

  render() {
    if (!this.theme) return;
    const ctx = this.ctx;
    const c = this.theme.canvas;
    const w = this.canvas.width;
    const h = this.canvas.height;
    const groundY = this.layout ? this.layout.groundY : Math.round(h * 0.85);

    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = "high";
    ctx.clearRect(0, 0, w, h);
    this._drawBackdrop(ctx, c, w, h, groundY);

    if (!this.state || !this.layout) return;

    this._drawGroundLineAndGuides(ctx, c);
    this._drawBricks(ctx, c);
    this._drawLegalHints(ctx, c);
    this._drawCaps(ctx, c);
    this._drawHoverPreview(ctx, c);
    this._drawCornerHud(ctx, c);
  }

  _drawBackdrop(ctx, c, w, h, groundY) {
    const horizonImg = this._images.horizonBg;
    const groundImg = this._images.groundBg;
    if (horizonImg) {
      // Draw painted horizon sky & scene filling canvas cleanly.
      ctx.drawImage(horizonImg, 0, 0, w, h);
      if (groundImg) {
        // Draw optional foreground strip seated along the bottom edge.
        const stripH = Math.round((groundImg.naturalHeight / groundImg.naturalWidth) * w);
        const stripY = Math.max(groundY - stripH * 0.34, h - stripH);
        ctx.drawImage(groundImg, 0, stripY, w, stripH);
      }
      return;
    }

    // Fallback procedural sky & meadow for themes without image assets.
    const sky = ctx.createLinearGradient(0, 0, 0, groundY - 40);
    sky.addColorStop(0, c.skyTop);
    sky.addColorStop(0.55, c.skyMid);
    sky.addColorStop(1, c.skyBottom);
    ctx.fillStyle = sky;
    ctx.fillRect(0, 0, w, groundY);

    // Puffy stylized clouds
    for (const cl of this._clouds) {
      this._drawCloud(ctx, cl.x * w, cl.y * groundY, 54 * cl.s, c);
    }

    // Far horizon haze & rolling hills
    ctx.fillStyle = c.hillFar;
    ctx.beginPath();
    ctx.moveTo(0, groundY - 48);
    ctx.quadraticCurveTo(w * 0.22, groundY - 78, w * 0.48, groundY - 52);
    ctx.quadraticCurveTo(w * 0.78, groundY - 82, w, groundY - 50);
    ctx.lineTo(w, groundY + 10);
    ctx.lineTo(0, groundY + 10);
    ctx.closePath();
    ctx.fill();

    ctx.fillStyle = c.hillNear;
    ctx.beginPath();
    ctx.moveTo(0, groundY - 26);
    ctx.quadraticCurveTo(w * 0.3, groundY - 46, w * 0.62, groundY - 28);
    ctx.quadraticCurveTo(w * 0.85, groundY - 42, w, groundY - 22);
    ctx.lineTo(w, groundY + 10);
    ctx.lineTo(0, groundY + 10);
    ctx.closePath();
    ctx.fill();

    // Foreground meadow ground
    const gr = ctx.createLinearGradient(0, groundY - 12, 0, h);
    gr.addColorStop(0, c.groundTop);
    gr.addColorStop(1, c.groundBottom);
    ctx.fillStyle = gr;
    ctx.fillRect(0, groundY - 6, w, h - groundY + 6);

    // Subtle grass tufts
    ctx.strokeStyle = c.grassTuft;
    ctx.lineWidth = 2;
    for (let i = 0; i < 42; i++) {
      const tx = ((i * 89 + 17) % (w - 20)) + 10;
      const ty = groundY + 12 + ((i * 37) % Math.max(18, h - groundY - 22));
      ctx.beginPath();
      ctx.moveTo(tx, ty);
      ctx.lineTo(tx - 4, ty - 8);
      ctx.moveTo(tx, ty);
      ctx.lineTo(tx + 3, ty - 9);
      ctx.stroke();
    }
  }

  _drawCloud(ctx, x, y, r, c) {
    ctx.fillStyle = c.cloudShadow;
    ctx.beginPath();
    ctx.ellipse(x, y + r * 0.18, r * 1.15, r * 0.34, 0, 0, Math.PI * 2);
    ctx.fill();

    ctx.fillStyle = c.cloudFill;
    ctx.beginPath();
    ctx.arc(x - r * 0.55, y + r * 0.04, r * 0.42, 0, Math.PI * 2);
    ctx.arc(x - r * 0.1, y - r * 0.18, r * 0.55, 0, Math.PI * 2);
    ctx.arc(x + r * 0.45, y - r * 0.02, r * 0.45, 0, Math.PI * 2);
    ctx.arc(x + r * 0.85, y + r * 0.1, r * 0.3, 0, Math.PI * 2);
    ctx.fillRect(x - r * 0.65, y, r * 1.5, r * 0.28);
    ctx.fill();
  }

  _drawGroundLineAndGuides(ctx, c) {
    const L = this.layout;
    // Ground baseline (subtle when painted meadow assets are active).
    ctx.save();
    ctx.strokeStyle = c.groundLine;
    ctx.lineWidth = this._images.horizonBg ? 1.5 : 3;
    ctx.globalAlpha = this._images.horizonBg ? 0.25 : 1.0;
    ctx.beginPath();
    ctx.moveTo(L.startX - 18, L.groundY);
    ctx.lineTo(L.startX + L.boardW + 18, L.groundY);
    ctx.stroke();
    ctx.restore();

    // Subtle horizontal guide line for any free fringe cap so row alignment is instant.
    ctx.save();
    ctx.setLineDash([6, 6]);
    ctx.strokeStyle = c.fringeGuide;
    ctx.lineWidth = 1.4;
    for (const cap of this.state.caps) {
      if (cap.location === "FREE_FRINGE") {
        const fc = this.fringeCapCenter(cap.row, cap.side);
        const y = fc.y + L.brickH * 0.5;
        ctx.beginPath();
        ctx.moveTo(L.startX, y);
        ctx.lineTo(L.startX + L.boardW, y);
        ctx.stroke();
      }
    }
    ctx.restore();
  }

  _drawBrick(ctx, rect, owner, c, alpha = 1.0, highlight = false) {
    ctx.save();
    ctx.globalAlpha = alpha;
    const { x, y, w, h } = rect;
    const sprite = owner === 0 ? this._images.brickOrange : this._images.brickRose;
    if (sprite) {
      ctx.drawImage(sprite, x, y, w, h);
      if (highlight) {
        ctx.strokeStyle = c.lastMoveGlow;
        ctx.lineWidth = 2.6;
        ctx.strokeRect(x + 1, y + 1, w - 2, h - 2);
      }
      ctx.restore();
      return;
    }

    const topCol = owner === 0 ? c.orangeBrickTop : c.roseBrickTop;
    const bodyCol = owner === 0 ? c.orangeBrickBody : c.roseBrickBody;
    const shadeCol = owner === 0 ? c.orangeBrickShade : c.roseBrickShade;
    const borderCol = owner === 0 ? c.orangeBrickBorder : c.roseBrickBorder;

    ctx.fillStyle = bodyCol;
    ctx.fillRect(x + 1, y + 1, w - 2, h - 2);

    // Top bevel highlight
    ctx.fillStyle = topCol;
    ctx.fillRect(x + 2, y + 2, w - 4, Math.max(3, h * 0.24));

    // Bottom bevel shade
    ctx.fillStyle = shadeCol;
    ctx.fillRect(x + 2, y + h - Math.max(3, h * 0.22), w - 4, Math.max(2, h * 0.2));

    // Crisp outline
    ctx.strokeStyle = highlight ? c.lastMoveGlow : borderCol;
    ctx.lineWidth = highlight ? 2.6 : 1.5;
    ctx.strokeRect(x + 1, y + 1, w - 2, h - 2);
    ctx.restore();
  }

  _drawBricks(ctx, c) {
    const last = this.state.last_action;
    for (const brick of this.state.bricks) {
      const isLast =
        last &&
        (last.action_type === "PLACE_BRICK" || last.action_type === "PLACE_BRICK_WITH_CAP") &&
        last.row === brick.row &&
        last.col === brick.col;
      this._drawBrick(ctx, this.brickRect(brick.row, brick.col), brick.owner, c, 1.0, isLast);
    }
  }

  _drawLegalHints(ctx, c) {
    if (!this.humanCanAct || this.state.status !== "ONGOING") return;
    const desiredType = this.attachCapMode ? "PLACE_BRICK_WITH_CAP" : "PLACE_BRICK";
    for (const act of this.state.legal_actions) {
      if (act.action_type !== desiredType) continue;
      const r = this.brickRect(act.row, act.col);
      ctx.fillStyle = c.legalHint;
      ctx.fillRect(r.x + 2, r.y + 2, r.w - 4, r.h - 4);
      ctx.strokeStyle = c.legalBorder;
      ctx.lineWidth = 1.2;
      ctx.strokeRect(r.x + 2, r.y + 2, r.w - 4, r.h - 4);
    }
  }

  _drawPaperHat(ctx, centerX, baseY, width, height, owner, c, isRetrievable = false, isHovered = false) {
    const sprite =
      owner === 0
        ? this._images.capSpriteOrange || this._tintedCaps[0] || this._images.capSprite
        : owner === 1
          ? this._images.capSpriteRose || this._tintedCaps[1] || this._images.capSprite
          : this._images.capSprite;

    if (sprite) {
      const assets = (this.theme && this.theme.assets) || {};
      const natW = sprite.naturalWidth || sprite.width || 256;
      const natH = sprite.naturalHeight || sprite.height || 176;
      const capScale = assets.capScale || 1.12;
      const drawW = width * capScale;
      const drawH = drawW * (natH / natW);
      ctx.save();
      if (isRetrievable && isHovered) {
        ctx.shadowColor = c.lastMoveGlow;
        ctx.shadowBlur = 16;
      } else if (owner === 0) {
        ctx.shadowColor = assets.capGlowOrange || "rgba(245,130,32,0.55)";
        ctx.shadowBlur = 7;
      } else if (owner === 1) {
        ctx.shadowColor = assets.capGlowRose || "rgba(224,90,135,0.55)";
        ctx.shadowBlur = 7;
      }
      ctx.drawImage(sprite, centerX - drawW * 0.5, baseY - drawH, drawW, drawH);
      ctx.restore();
      return;
    }

    let light, mid, dark, stroke;
    if (owner === 0) {
      light = c.capOrangeLight;
      mid = c.capOrangeMid;
      dark = c.capOrangeDark;
      stroke = c.capOrangeStroke;
    } else if (owner === 1) {
      light = c.capRoseLight;
      mid = c.capRoseMid;
      dark = c.capRoseDark;
      stroke = c.capRoseStroke;
    } else {
      light = c.capFreeLight;
      mid = c.capFreeMid;
      dark = c.capFreeDark;
      stroke = c.capFreeStroke;
    }

    const hw = width * 0.56;
    ctx.save();
    if (isRetrievable && isHovered) {
      ctx.shadowColor = c.lastMoveGlow;
      ctx.shadowBlur = 14;
    }

    // Left triangular facet
    ctx.fillStyle = light;
    ctx.beginPath();
    ctx.moveTo(centerX, baseY - height);
    ctx.lineTo(centerX - hw, baseY);
    ctx.lineTo(centerX, baseY);
    ctx.closePath();
    ctx.fill();

    // Right triangular facet
    ctx.fillStyle = mid;
    ctx.beginPath();
    ctx.moveTo(centerX, baseY - height);
    ctx.lineTo(centerX + hw, baseY);
    ctx.lineTo(centerX, baseY);
    ctx.closePath();
    ctx.fill();

    // Folded bottom brim
    const brimH = Math.max(5, height * 0.28);
    ctx.fillStyle = dark;
    ctx.beginPath();
    ctx.moveTo(centerX - hw * 1.04, baseY);
    ctx.lineTo(centerX + hw * 1.04, baseY);
    ctx.lineTo(centerX + hw * 0.94, baseY - brimH);
    ctx.lineTo(centerX - hw * 0.94, baseY - brimH);
    ctx.closePath();
    ctx.fill();

    // Crisp folds & outline
    ctx.strokeStyle = isRetrievable && isHovered ? c.lastMoveGlow : stroke;
    ctx.lineWidth = isRetrievable && isHovered ? 2.4 : 1.4;
    ctx.beginPath();
    ctx.moveTo(centerX, baseY - height);
    ctx.lineTo(centerX - hw, baseY);
    ctx.lineTo(centerX + hw, baseY);
    ctx.closePath();
    ctx.stroke();

    ctx.strokeStyle = stroke;
    ctx.lineWidth = 1.0;
    ctx.beginPath();
    ctx.moveTo(centerX, baseY - height);
    ctx.lineTo(centerX, baseY - brimH);
    ctx.stroke();

    ctx.restore();
  }

  _drawCaps(ctx, c) {
    const L = this.layout;
    const capH = Math.max(18, L.brickH * 1.05);
    const legalRetrieveIds = new Set(
      this.humanCanAct
        ? this.state.legal_actions
            .filter((a) => a.action_type === "RETRIEVE_CAP")
            .map((a) => a.cap_id)
        : []
    );

    for (const cap of this.state.caps) {
      if (cap.location === "IN_RESERVE") continue;
      if (cap.location === "FREE_FRINGE") {
        const fc = this.fringeCapCenter(cap.row, cap.side);
        this._drawPaperHat(ctx, fc.x, fc.y + L.brickH * 0.72, L.brickW * 0.92, capH, -1, c);
      } else if (cap.location === "FREE_IN_PYRAMID") {
        const br = this.brickRect(cap.row, cap.col);
        this._drawPaperHat(ctx, br.x + br.w * 0.5, br.y + br.h * 0.65, L.brickW * 0.92, capH, -1, c);
      } else if (cap.location === "ON_WALL") {
        const br = this.brickRect(cap.row, cap.col);
        const retrievable = legalRetrieveIds.has(cap.cap_id);
        const hovered = retrievable && this.hoverCapId === cap.cap_id;
        this._drawPaperHat(
          ctx,
          br.x + br.w * 0.5,
          br.y + 1,
          L.brickW * 0.94,
          capH,
          cap.owner,
          c,
          retrievable,
          hovered
        );
      }
    }
  }

  _drawHoverPreview(ctx, c) {
    if (!this.humanCanAct || !this.hoverSlot || this.state.status !== "ONGOING") return;
    const r = this.brickRect(this.hoverSlot.row, this.hoverSlot.col);
    this._drawBrick(ctx, r, this.state.turn, c, 0.58, true);
    if (this.attachCapMode) {
      const capH = Math.max(18, this.layout.brickH * 1.05);
      ctx.save();
      ctx.globalAlpha = 0.72;
      this._drawPaperHat(ctx, r.x + r.w * 0.5, r.y + 1, this.layout.brickW * 0.94, capH, this.state.turn, c);
      ctx.restore();
    }
  }

  _drawCornerHud(ctx, c) {
    const [bricksO, bricksR] = this.state.brick_counts;
    ctx.save();
    ctx.font = c.hudFont || "800 32px -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif";
    ctx.shadowColor = c.hudShadow;
    ctx.shadowBlur = 4;
    ctx.textBaseline = "top";

    ctx.fillStyle = c.hudOrange;
    ctx.textAlign = "left";
    ctx.fillText(String(bricksO), 18, 12);

    ctx.fillStyle = c.hudRose;
    ctx.textAlign = "right";
    ctx.fillText(String(bricksR), this.canvas.width - 18, 12);
    ctx.restore();
  }
}
