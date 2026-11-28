// First-time menu intro overlays with hand-drawn SVG arrows and annotations.

App.menu_guide_svg_ns = `http://www.w3.org/2000/svg`
App.menu_guide_active = null

// Curated warm-chalk accents that stay crisp on dark translucent overlays across all themes.
App.menu_guide_palette = [
  `#ffe8a3`,
  `#a8e6ff`,
  `#ffb8a1`,
  `#b8f2c8`,
  `#d8c2ff`,
  `#fff3b0`,
]

App.menu_guides = {
  menu: {
    title: `Welcome to the Menu!`,
    subtitle: `Here's a quick look around — press 1-9 for shortcuts`,
    touch_subtitle: `Here's a quick look at what each button does`,
    items: {
      menu_opts_upload: `Upload files, pastebins & links`,
      menu_opts_fresh: `Jump straight to the newest post`,
      menu_opts_explore: `Roll random or next posts by type`,
      menu_opts_browse: `Browse full lists of posts & reactions`,
      menu_opts_search: `Find posts, reactions, or users`,
      menu_opts_admin: `Moderate posts, users & inbox`,
      menu_opts_you: `Your posts, themes & settings`,
      menu_opts_links: `Quick shortcuts & extra links`,
      menu_opts_login: `Sign in to your account`,
      menu_opts_register: `Create a new account`,
    },
  },
  you: {
    title: `Your Corner`,
    subtitle: `Manage your uploads, look & account`,
    touch_subtitle: `Manage your uploads, look & account`,
    items: {
      you_opts_explore: `Explore random & next of your posts`,
      you_opts_posts: `See everything you've uploaded`,
      you_opts_reactions: `View all reactions you've left`,
      you_opts_edit_settings: `Pick themes, font size & style`,
      you_opts_edit_name: `Change your public display name`,
      you_opts_edit_password: `Update your account password`,
      you_opts_logout: `Sign out of your session`,
      you_opts_back: `Head back to the main menu`,
    },
  },
}

// Return whether the user has already seen the guide for a given menu name.
App.is_menu_guide_seen = (name) => {
  let seen = App.storage && App.storage.menu_guide_seen

  if (!seen || (typeof seen !== `object`)) {
    return false
  }

  return Boolean(seen[name])
}

// Persist in localStorage that the guide for a menu has been shown.
App.mark_menu_guide_seen = (name) => {
  if (!App.storage || (typeof App.storage !== `object`)) {
    App.storage = {}
  }

  if (!App.storage.menu_guide_seen || (typeof App.storage.menu_guide_seen !== `object`)) {
    App.storage.menu_guide_seen = {}
  }

  App.storage.menu_guide_seen[name] = true

  try {
    App.save_storage()
  }
  catch (err) {
    // Ignore storage quota or private-mode errors so menu behavior is unaffected.
  }
}

// Clear saved seen state for one menu or all guided menus (handy for replaying).
App.reset_menu_guide = (name = ``) => {
  if (!App.storage || !App.storage.menu_guide_seen) {
    return
  }

  if (name) {
    delete App.storage.menu_guide_seen[name]
  }
  else {
    delete App.storage.menu_guide_seen
  }

  try {
    App.save_storage()
  }
  catch (err) {
    // Ignore storage errors.
  }
}

// Called from opts.js whenever a menu modal finishes opening.
App.on_menu_opts_show = (name) => {
  if (App.menu_guide_active && (App.menu_guide_active.name !== name)) {
    App.hide_menu_guide()
  }

  if (App.menu_guides[name]) {
    App.maybe_show_menu_guide(name)
  }
}

// Called from opts.js whenever a menu modal closes.
App.on_menu_opts_close = (name) => {
  if (App.menu_guide_active && (App.menu_guide_active.name === name)) {
    App.hide_menu_guide()
  }
}

// Show the guide automatically on first visit to a supported menu.
App.maybe_show_menu_guide = (name) => {
  if (!App.menu_guides[name]) {
    return
  }

  if (App.is_menu_guide_seen(name)) {
    return
  }

  App.mark_menu_guide_seen(name)
  App.show_menu_guide(name)
}

// Deterministic pseudo-random number in [-1, 1] for organic hand-drawn jitter.
App.menu_guide_jitter = (seed) => {
  let raw = Math.sin(seed * 127.1 + 311.7) * 43758.5453123
  let frac = raw - Math.floor(raw)
  return frac * 2 - 1
}

// Create an SVG element with optional attributes.
App.menu_guide_svg_el = (tag, attrs = {}) => {
  let el = document.createElementNS(App.menu_guide_svg_ns, tag)

  for (let key in attrs) {
    el.setAttribute(key, String(attrs[key]))
  }

  return el
}

// Collect visible buttons in a menu modal that have guide annotations.
App.get_menu_guide_targets = (name, msg) => {
  let guide = App.menu_guides[name]

  if (!guide || !msg || !msg.content) {
    return []
  }

  let buttons = DOM.els(`.aero_button`, msg.content)
  let targets = []

  for (let btn of buttons) {
    let desc = guide.items[btn.id]

    if (!desc) {
      continue
    }

    if (DOM.is_hidden(btn)) {
      continue
    }

    let style = window.getComputedStyle(btn)

    if ((style.display === `none`) || (style.visibility === `hidden`)) {
      continue
    }

    let rect = btn.getBoundingClientRect()

    if ((rect.width <= 0) || (rect.height <= 0)) {
      continue
    }

    let label_el = DOM.el(`.button_text_label`, btn)
    let label = label_el ? label_el.textContent.trim() : btn.textContent.trim()

    targets.push({
      id: btn.id,
      el: btn,
      label,
      desc,
      rect,
    })
  }

  return targets
}

// Resolve vertical overlaps among annotation cards on one side of the menu.
App.resolve_guide_stack = (entries, min_y, max_y, gap) => {
  if (!entries.length) {
    return
  }

  // Forward pass: keep each card below the previous card with breathing room.
  for (let i = 0; i < entries.length; i++) {
    let item = entries[i]

    if (i === 0) {
      item.top = Math.max(min_y, item.ideal_top)
    }
    else {
      let prev = entries[i - 1]
      let floor = prev.top + prev.height + gap
      item.top = Math.max(item.ideal_top, floor)
    }
  }

  // Backward pass: pull upward if the stack overflows the bottom edge.
  let last = entries[entries.length - 1]
  let overflow = last.top + last.height - max_y

  if (overflow > 0) {
    last.top -= overflow

    for (let i = entries.length - 2; i >= 0; i--) {
      let item = entries[i]
      let next = entries[i + 1]
      let ceiling = next.top - gap - item.height

      if (item.top > ceiling) {
        item.top = ceiling
      }
    }
  }

  // Final top clamp so the top-most card stays inside the viewport.
  if (entries[0].top < min_y) {
    entries[0].top = min_y

    for (let i = 1; i < entries.length; i++) {
      let prev = entries[i - 1]
      let floor = prev.top + prev.height + gap

      if (entries[i].top < floor) {
        entries[i].top = floor
      }
    }
  }
}

// Build hand-drawn SVG shaft, faint sketch echo, and asymmetric curved arrowhead.
App.build_drawn_arrow = (x1, y1, x2, y2, seed, color, side) => {
  let dx = x2 - x1
  let dy = y2 - y1
  let dist = Math.hypot(dx, dy) || 1
  let ux = dx / dist
  let uy = dy / dist
  let nx = -uy
  let ny = ux
  let j1 = App.menu_guide_jitter(seed + 1.3)
  let j2 = App.menu_guide_jitter(seed + 5.7)
  let j3 = App.menu_guide_jitter(seed + 11.1)

  // Gentle organic arc that bows softly away from the straight line.
  let bow_dir = seed % 2 === 0 ? -1 : 1
  let bow = Math.min(26, Math.max(10, dist * 0.16)) * bow_dir + j1 * 6
  let swoop = bow * 0.55 + j2 * 5

  // Cubic Bezier control points for an authentic hand-sketched sweep.
  let cx1 = x1 + dx * 0.34 + nx * bow
  let cy1 = y1 + dy * 0.34 + ny * bow
  let cx2 = x1 + dx * 0.72 + nx * swoop
  let cy2 = y1 + dy * 0.72 + ny * swoop
  let main_d = `M ${x1.toFixed(1)} ${y1.toFixed(1)} C ${cx1.toFixed(1)} ${cy1.toFixed(1)}, ${cx2.toFixed(1)} ${cy2.toFixed(1)}, ${x2.toFixed(1)} ${y2.toFixed(1)}`

  // Faint offset second stroke gives a double-inked sketchbook texture.
  let s_x1 = x1 + ux * 3 + nx * 1.4
  let s_y1 = y1 + uy * 3 + ny * 1.4
  let s_cx1 = cx1 + nx * (2.2 * (j2 >= 0 ? 1 : -1)) + ux * 1.2
  let s_cy1 = cy1 + ny * (2.2 * (j2 >= 0 ? 1 : -1)) + uy * 1.2
  let s_cx2 = cx2 - nx * 1.8 + j3 * 1.6
  let s_cy2 = cy2 - ny * 1.8 - j1 * 1.6
  let s_x2 = x2 - ux * 2.5 - nx * 0.9
  let s_y2 = y2 - uy * 2.5 - ny * 0.9
  let echo_d = `M ${s_x1.toFixed(1)} ${s_y1.toFixed(1)} C ${s_cx1.toFixed(1)} ${s_cy1.toFixed(1)}, ${s_cx2.toFixed(1)} ${s_cy2.toFixed(1)}, ${s_x2.toFixed(1)} ${s_y2.toFixed(1)}`

  // Compute exact curve tangent at the tip (t = 1) so the arrowhead aligns cleanly.
  let tx = x2 - cx2
  let ty = y2 - cy2
  let angle = Math.atan2(ty, tx)
  let spread_a = 0.52 + j1 * 0.07
  let spread_b = 0.48 - j2 * 0.07
  let len_a = 12.5 + j3 * 1.6
  let len_b = 11.2 - j1 * 1.4

  let ax = x2 - Math.cos(angle - spread_a) * len_a
  let ay = y2 - Math.sin(angle - spread_a) * len_a
  let bx = x2 - Math.cos(angle + spread_b) * len_b
  let by = y2 - Math.sin(angle + spread_b) * len_b

  // Slightly curved barbs instead of stiff geometric triangles.
  let mid_ax = (x2 + ax) * 0.5 - Math.sin(angle) * 1.6
  let mid_ay = (y2 + ay) * 0.5 + Math.cos(angle) * 1.6
  let mid_bx = (x2 + bx) * 0.5 + Math.sin(angle) * 1.4
  let mid_by = (y2 + by) * 0.5 - Math.cos(angle) * 1.4
  let head_d = `M ${ax.toFixed(1)} ${ay.toFixed(1)} Q ${mid_ax.toFixed(1)} ${mid_ay.toFixed(1)} ${x2.toFixed(1)} ${y2.toFixed(1)} Q ${mid_bx.toFixed(1)} ${mid_by.toFixed(1)} ${bx.toFixed(1)} ${by.toFixed(1)}`

  // Small decorative hand-drawn ink flourish near the tail of the arrow.
  let tail_side = side === `left` ? -1 : 1
  let dot_x = x1 + tail_side * 2.5
  let dot_y = y1 + j3 * 1.2

  let group = App.menu_guide_svg_el(`g`, {
    class: `menu_guide_arrow_group`,
  })

  group.style.setProperty(`--guide_accent`, color)

  let echo_path = App.menu_guide_svg_el(`path`, {
    class: `menu_guide_arrow_echo`,
    d: echo_d,
  })

  let main_path = App.menu_guide_svg_el(`path`, {
    class: `menu_guide_arrow_main`,
    d: main_d,
  })

  let head_path = App.menu_guide_svg_el(`path`, {
    class: `menu_guide_arrow_head`,
    d: head_d,
  })

  let tail_dot = App.menu_guide_svg_el(`circle`, {
    class: `menu_guide_arrow_dot`,
    cx: dot_x.toFixed(1),
    cy: dot_y.toFixed(1),
    r: `2.4`,
  })

  group.appendChild(echo_path)
  group.appendChild(main_path)
  group.appendChild(head_path)
  group.appendChild(tail_dot)

  return {
    group,
    paths: [main_path, echo_path, head_path],
  }
}

// Create the welcome header with a hand-drawn underline squiggle and dismiss button.
App.create_menu_guide_header = (guide) => {
  let header = DOM.create(`div`, `menu_guide_header`)
  let title_wrap = DOM.create(`div`, `menu_guide_title_wrap`)
  let sparkle_left = DOM.create(`span`, `menu_guide_sparkle`)
  sparkle_left.textContent = `✦`
  let title = DOM.create(`div`, `menu_guide_title`)
  title.textContent = guide.title
  let sparkle_right = DOM.create(`span`, `menu_guide_sparkle`)
  sparkle_right.textContent = `✦`
  title_wrap.appendChild(sparkle_left)
  title_wrap.appendChild(title)
  title_wrap.appendChild(sparkle_right)

  // Hand-drawn wavy underline beneath the welcome heading.
  let underline = App.menu_guide_svg_el(`svg`, {
    class: `menu_guide_underline`,
    viewBox: `0 0 220 14`,
    preserveAspectRatio: `none`,
  })

  let wave_1 = App.menu_guide_svg_el(`path`, {
    d: `M 4 9 Q 56 2, 112 7 T 216 6`,
  })

  let wave_2 = App.menu_guide_svg_el(`path`, {
    class: `menu_guide_underline_echo`,
    d: `M 14 11 Q 72 5, 130 9 T 206 9`,
  })

  underline.appendChild(wave_1)
  underline.appendChild(wave_2)
  let subtitle = DOM.create(`div`, `menu_guide_subtitle`)
  let use_touch_copy = App.is_touch && App.is_touch()
  subtitle.textContent = use_touch_copy ? guide.touch_subtitle : guide.subtitle

  let dismiss = DOM.create(`button`, `menu_guide_dismiss`)
  dismiss.type = `button`
  dismiss.textContent = `Got it`

  DOM.ev(dismiss, `click`, (e) => {
    e.stopPropagation()
    App.hide_menu_guide()
  })

  header.appendChild(title_wrap)
  header.appendChild(underline)
  header.appendChild(subtitle)
  header.appendChild(dismiss)
  return header
}

// Highlight one annotation pair when hovering its matching menu button.
App.set_menu_guide_highlight = (active_id = ``) => {
  let state = App.menu_guide_active

  if (!state || !state.layer) {
    return
  }

  let has_active = Boolean(active_id)
  state.layer.classList.toggle(`has_hover`, has_active)

  for (let pair of state.pairs) {
    let matched = has_active && (pair.id === active_id)
    pair.card.classList.toggle(`is_active`, matched)

    if (pair.arrow_group) {
      pair.arrow_group.classList.toggle(`is_active`, matched)
    }
  }
}

// Render the wide-screen annotated layout with alternating left/right callouts and drawn arrows.
App.render_menu_guide_side_layout = (state, targets, animate) => {
  let layer = state.layer
  let guide = state.guide
  let win_rect = state.msg.window.getBoundingClientRect()
  let vw = window.innerWidth
  let vh = window.innerHeight
  let edge_pad = 14
  let side_space = Math.min(win_rect.left, vw - win_rect.right)
  let arrow_gap = Math.min(96, Math.max(44, Math.round(side_space * 0.25)))
  let max_card_w = Math.min(255, Math.max(132, Math.floor(side_space - arrow_gap - edge_pad - 6)))

  let svg = App.menu_guide_svg_el(`svg`, {
    class: `menu_guide_svg`,
    viewBox: `0 0 ${vw} ${vh}`,
    width: vw,
    height: vh,
  })

  layer.appendChild(svg)

  let header = App.create_menu_guide_header(guide)
  header.style.visibility = `hidden`
  layer.appendChild(header)
  let header_rect = header.getBoundingClientRect()
  let header_h = header_rect.height
  let header_w = header_rect.width
  let left_min_y = 14
  let right_min_y = 14

  // Place header centered above the menu when room allows, otherwise tuck into top-left corner.
  if ((win_rect.top - header_h - 18) >= 10) {
    let center_x = win_rect.left + win_rect.width * 0.5
    let header_left = Math.min(Math.max(12, center_x - header_w * 0.5), vw - header_w - 12)
    let header_top = Math.max(10, win_rect.top - header_h - 16)
    header.style.left = `${Math.round(header_left)}px`
    header.style.top = `${Math.round(header_top)}px`
  }
  else {
    header.classList.add(`is_corner`)
    let corner_w = Math.min(header_w, Math.max(160, Math.floor(win_rect.left - 24)))
    header.style.maxWidth = `${corner_w}px`
    header.style.left = `14px`
    header.style.top = `12px`
    header_h = header.getBoundingClientRect().height
    left_min_y = Math.max(left_min_y, Math.round(header_h + 24))
  }

  header.style.visibility = ``

  // Filter out buttons scrolled outside the visible menu window.
  let visible_targets = targets.filter((t) => {
    let mid_y = t.rect.top + t.rect.height * 0.5
    return (mid_y >= (win_rect.top + 4)) && (mid_y <= (win_rect.bottom - 4))
  })

  let left_entries = []
  let right_entries = []

  // Build cards first so their real measured heights feed the collision resolver.
  for (let i = 0; i < visible_targets.length; i++) {
    let target = visible_targets[i]
    let side = i % 2 === 0 ? `left` : `right`
    let color = App.menu_guide_palette[i % App.menu_guide_palette.length]
    let card = DOM.create(`div`, `menu_guide_card menu_guide_card_${side}`)
    card.style.maxWidth = `${max_card_w}px`
    card.style.setProperty(`--guide_accent`, color)
    let tilt = (App.menu_guide_jitter(i + 3.1) * 1.9).toFixed(2)
    card.style.setProperty(`--guide_tilt`, `${tilt}deg`)

    let text = DOM.create(`div`, `menu_guide_card_text`)
    text.textContent = target.desc
    card.appendChild(text)
    card.style.visibility = `hidden`
    layer.appendChild(card)

    let card_rect = card.getBoundingClientRect()
    let btn_cy = target.rect.top + target.rect.height * 0.5
    let fan_nudge = 0

    if (visible_targets.length > 1) {
      let norm = (i / (visible_targets.length - 1)) * 2 - 1
      fan_nudge = norm * 14
    }

    let entry = {
      index: i,
      side,
      color,
      target,
      card,
      width: card_rect.width,
      height: card_rect.height,
      ideal_top: btn_cy - card_rect.height * 0.5 + fan_nudge,
      top: 0,
    }

    if (side === `left`) {
      left_entries.push(entry)
    }
    else {
      right_entries.push(entry)
    }
  }

  let max_y = vh - 14
  let card_gap = 12
  App.resolve_guide_stack(left_entries, left_min_y, max_y, card_gap)
  App.resolve_guide_stack(right_entries, right_min_y, max_y, card_gap)

  let all_entries = left_entries.concat(right_entries)
  all_entries.sort((a, b) => a.index - b.index)
  let reduce_motion = Boolean(window.matchMedia && window.matchMedia(`(prefers-reduced-motion: reduce)`).matches)
  let do_animate = animate && !reduce_motion
  let max_anim_delay = 0

  for (let entry of all_entries) {
    let stagger_x = Math.round(App.menu_guide_jitter(entry.index + 8.4) * Math.min(12, Math.max(0, side_space - entry.width - arrow_gap - edge_pad)))
    let card_left

    if (entry.side === `left`) {
      let base_left = win_rect.left - arrow_gap - entry.width
      card_left = Math.max(edge_pad, Math.min(win_rect.left - 38 - entry.width, base_left + stagger_x))
    }
    else {
      let base_left = win_rect.right + arrow_gap
      card_left = Math.min(vw - edge_pad - entry.width, Math.max(win_rect.right + 38, base_left + stagger_x))
    }

    entry.card.style.left = `${Math.round(card_left)}px`
    entry.card.style.top = `${Math.round(entry.top)}px`
    entry.card.style.visibility = ``

    // Anchor arrow cleanly from the inner edge of the card to the outer edge of the button.
    let btn_rect = entry.target.rect
    let card_cy = entry.top + entry.height * 0.5
    let btn_cy = btn_rect.top + btn_rect.height * 0.5 + App.menu_guide_jitter(entry.index + 17.2) * 2.5
    let x1 = entry.side === `left` ? card_left + entry.width + 6 : card_left - 6
    let y1 = card_cy + Math.max(-6, Math.min(6, (btn_cy - card_cy) * 0.18))
    let x2 = entry.side === `left` ? btn_rect.left - 5 : btn_rect.right + 5
    let y2 = btn_cy

    let arrow = App.build_drawn_arrow(x1, y1, x2, y2, entry.index + 1, entry.color, entry.side)
    svg.appendChild(arrow.group)

    if (do_animate) {
      let delay_ms = 65 + entry.index * 65
      entry.card.classList.add(`is_animating`)
      entry.card.style.setProperty(`--guide_delay`, `${delay_ms + 90}ms`)
      max_anim_delay = Math.max(max_anim_delay, delay_ms + 230)

      for (let p_idx = 0; p_idx < arrow.paths.length; p_idx++) {
        let path = arrow.paths[p_idx]
        let len = Math.ceil(path.getTotalLength())
        path.style.strokeDasharray = `${len}`
        path.style.strokeDashoffset = `${len}`
        let p_delay = p_idx === 2 ? delay_ms + 230 : delay_ms + p_idx * 45
        path.style.setProperty(`--guide_delay`, `${p_delay}ms`)
      }
    }

    state.pairs.push({
      id: entry.target.id,
      card: entry.card,
      arrow_group: arrow.group,
    })
  }

  if (do_animate) {
    layer.classList.add(`is_entering`)

    window.requestAnimationFrame(() => {
      window.requestAnimationFrame(() => {
        if (App.menu_guide_active !== state) {
          return
        }

        layer.classList.add(`is_drawn`)

        // Remove entrance state after animations complete so hover transitions respond instantly.
        let done_timer = setTimeout(() => {
          if (App.menu_guide_active === state) {
            layer.classList.remove(`is_entering`)
          }
        }, max_anim_delay + 420)

        state.cleanups.push(() => {
          clearTimeout(done_timer)
        })
      })
    })
  }
  else {
    layer.classList.add(`is_drawn`)
  }
}

// Render a compact sketchbook legend sheet on narrow/mobile screens where side margins are tight.
App.render_menu_guide_compact_layout = (state, targets, animate) => {
  let layer = state.layer
  let guide = state.guide
  let win_rect = state.msg.window.getBoundingClientRect()
  let vw = window.innerWidth
  let vh = window.innerHeight
  layer.classList.add(`is_compact`)

  let sheet = DOM.create(`div`, `menu_guide_sheet`)
  let header = App.create_menu_guide_header(guide)
  header.classList.add(`is_sheet_header`)
  sheet.appendChild(header)

  let list = DOM.create(`div`, `menu_guide_sheet_list`)

  for (let i = 0; i < targets.length; i++) {
    let target = targets[i]
    let color = App.menu_guide_palette[i % App.menu_guide_palette.length]
    let row = DOM.create(`div`, `menu_guide_sheet_item`)
    row.style.setProperty(`--guide_accent`, color)

    let dot = DOM.create(`span`, `menu_guide_sheet_dot`)
    let name_el = DOM.create(`span`, `menu_guide_sheet_name`)
    name_el.textContent = target.label
    let sep = DOM.create(`span`, `menu_guide_sheet_sep`)
    sep.textContent = `→`
    let desc_el = DOM.create(`span`, `menu_guide_sheet_desc`)
    desc_el.textContent = target.desc

    row.appendChild(dot)
    row.appendChild(name_el)
    row.appendChild(sep)
    row.appendChild(desc_el)
    list.appendChild(row)

    state.pairs.push({
      id: target.id,
      card: row,
      arrow_group: null,
    })
  }

  sheet.appendChild(list)

  // Allow the sheet to expand beyond its default height when extra room exists below the menu,
  // without ever shrinking shorter menus below the consistent mobile sheet height.
  let default_max_h = Math.floor(vh * 0.42)
  let available_below = Math.floor(vh - win_rect.bottom - 22)

  if (available_below > default_max_h) {
    sheet.style.maxHeight = `${Math.min(available_below, Math.floor(vh * 0.55))}px`
  }

  layer.appendChild(sheet)

  // Draw a playful hand-sketched arrow from the top of the sheet toward the menu box if space allows.
  let sheet_rect = sheet.getBoundingClientRect()

  if (sheet_rect.top > (win_rect.bottom + 14)) {
    let svg = App.menu_guide_svg_el(`svg`, {
      class: `menu_guide_svg`,
      viewBox: `0 0 ${vw} ${vh}`,
      width: vw,
      height: vh,
    })

    let start_x = vw * 0.5 + 18
    let start_y = sheet_rect.top - 4
    let end_x = vw * 0.5
    let end_y = win_rect.bottom + 6
    let arrow = App.build_drawn_arrow(start_x, start_y, end_x, end_y, 2, App.menu_guide_palette[0], `right`)
    svg.appendChild(arrow.group)
    layer.insertBefore(svg, sheet)
  }

  let reduce_motion = Boolean(window.matchMedia && window.matchMedia(`(prefers-reduced-motion: reduce)`).matches)

  if (animate && !reduce_motion) {
    layer.classList.add(`is_entering`)

    window.requestAnimationFrame(() => {
      window.requestAnimationFrame(() => {
        if (App.menu_guide_active !== state) {
          return
        }

        layer.classList.add(`is_drawn`)
      })
    })
  }
  else {
    layer.classList.add(`is_drawn`)
  }
}

// Build or rebuild the guide layer for the currently active menu state.
App.layout_menu_guide = (state, animate = false) => {
  if (!state || !state.msg || !state.msg.is_open()) {
    App.hide_menu_guide()
    return
  }

  let targets = App.get_menu_guide_targets(state.name, state.msg)

  if (!targets.length) {
    App.hide_menu_guide()
    return
  }

  let layer = state.layer
  layer.innerHTML = ``
  layer.className = `menu_guide_layer`
  state.pairs = []

  // Match the menu window z-index so arrows sit cleanly over the backdrop and menu border,
  // while any later modal opened on top (which gets zIndex + 2) still layers above us.
  let win_z = parseInt(state.msg.window.style.zIndex, 10) || 50000002
  layer.style.zIndex = String(win_z)

  let win_rect = state.msg.window.getBoundingClientRect()
  let side_space = Math.min(win_rect.left, window.innerWidth - win_rect.right)

  if (side_space >= 188) {
    App.render_menu_guide_side_layout(state, targets, animate)
  }
  else {
    App.render_menu_guide_compact_layout(state, targets, animate)
  }
}

// Show the annotated welcome guide over an open menu modal.
App.show_menu_guide = (name) => {
  let guide = App.menu_guides[name]
  let msg = App[`msg_${name}`]

  if (!guide || !msg || !msg.is_open()) {
    return
  }

  App.hide_menu_guide()

  let layer = DOM.create(`div`, `menu_guide_layer`, `menu_guide_layer`)
  layer.setAttribute(`aria-label`, guide.title)
  document.body.appendChild(layer)

  let state = {
    name,
    guide,
    msg,
    layer,
    pairs: [],
    cleanups: [],
  }

  App.menu_guide_active = state

  // Dismiss the guide immediately when the user activates any menu button,
  // before the button opens a sub-dialog (e.g. Explore, Settings, Name, You).
  let on_window_activate = (e) => {
    if (e.target && e.target.closest(`.aero_button, .aero_button_2`)) {
      if (App.menu_guide_active === state) {
        App.hide_menu_guide()
      }
    }
  }

  msg.window.addEventListener(`click`, on_window_activate, true)
  msg.window.addEventListener(`auxclick`, on_window_activate, true)
  msg.window.addEventListener(`contextmenu`, on_window_activate, true)

  state.cleanups.push(() => {
    msg.window.removeEventListener(`click`, on_window_activate, true)
    msg.window.removeEventListener(`auxclick`, on_window_activate, true)
    msg.window.removeEventListener(`contextmenu`, on_window_activate, true)
  })

  // Highlight matching annotation when hovering a menu button on desktop.
  let on_window_mouseover = (e) => {
    if (App.is_touch && App.is_touch()) {
      return
    }

    let btn = e.target && e.target.closest(`.aero_button`)
    App.set_menu_guide_highlight(btn ? btn.id : ``)
  }

  let on_window_mouseleave = () => {
    App.set_menu_guide_highlight(``)
  }

  msg.window.addEventListener(`mouseover`, on_window_mouseover)
  msg.window.addEventListener(`mouseleave`, on_window_mouseleave)

  state.cleanups.push(() => {
    msg.window.removeEventListener(`mouseover`, on_window_mouseover)
    msg.window.removeEventListener(`mouseleave`, on_window_mouseleave)
  })

  // Reposition smoothly on window resize or inner menu scroll.
  let relayout_frame = 0

  function schedule_relayout() {
    if (relayout_frame) {
      return
    }

    relayout_frame = window.requestAnimationFrame(() => {
      relayout_frame = 0

      if (App.menu_guide_active === state) {
        App.layout_menu_guide(state, false)
      }
    })
  }

  window.addEventListener(`resize`, schedule_relayout)

  state.cleanups.push(() => {
    window.removeEventListener(`resize`, schedule_relayout)

    if (relayout_frame) {
      window.cancelAnimationFrame(relayout_frame)
    }
  })

  if (msg.content_container) {
    msg.content_container.addEventListener(`scroll`, schedule_relayout)

    state.cleanups.push(() => {
      msg.content_container.removeEventListener(`scroll`, schedule_relayout)
    })
  }

  // Defer initial layout by one frame so modal geometry is completely settled.
  let init_frame = window.requestAnimationFrame(() => {
    if (App.menu_guide_active === state) {
      App.layout_menu_guide(state, true)
    }
  })

  state.cleanups.push(() => {
    window.cancelAnimationFrame(init_frame)
  })
}

// Cleanly remove the active menu guide overlay and all attached listeners.
App.hide_menu_guide = () => {
  let state = App.menu_guide_active

  if (!state) {
    return
  }

  App.menu_guide_active = null

  for (let cleanup of state.cleanups) {
    cleanup()
  }

  if (state.layer && state.layer.parentNode) {
    state.layer.remove()
  }
}
