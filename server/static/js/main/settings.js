App.settings_delay = 500

// Read a saved display preference from localStorage, falling back to the given default.
App.get_setting = (name, fallback = ``) => {
  let value = App.storage ? App.storage[name] : undefined

  if ((value === undefined) || (value === null) || (value === ``)) {
    return fallback
  }

  return String(value)
}

// Save a display preference in localStorage.
App.save_setting = (name, value) => {
  if (!App.storage || (typeof App.storage !== `object`)) {
    App.storage = {}
  }

  App.storage[name] = value
  App.save_storage()
}

// Remove a display preference from localStorage.
App.clear_setting = (name) => {
  if (!App.storage || (typeof App.storage !== `object`)) {
    return
  }

  delete App.storage[name]
  App.save_storage()
}

// Return the saved theme key if it matches a known theme, or an empty string otherwise.
App.get_saved_theme = () => {
  let key = App.get_setting(`theme`, ``)

  if (key && App.theme_colors && App.theme_colors[key]) {
    return key
  }

  return ``
}

// Apply saved theme and font preferences before first paint.
App.apply_saved_settings = () => {
  let saved_theme = App.get_saved_theme()

  if (saved_theme) {
    App.apply_theme_colors(App.theme_colors[saved_theme])
  }

  let saved_font_size = App.get_setting(`font_size`, ``)

  if (saved_font_size) {
    App.set_css_var(`font_size`, `${App.sanitize_font_size(saved_font_size)}px`)
  }

  let saved_font_family = App.get_setting(`font_family`, ``).trim()

  if (saved_font_family) {
    App.set_css_var(`font_family`, saved_font_family)
  }
}

// Redirect logged-in users to /welcome on their first visit to the upload page in this browser.
App.maybe_redirect_to_welcome = () => {
  if (!App.is_user || (App.mode !== `upload`)) {
    return false
  }

  if (App.storage.welcomed || App.get_saved_theme()) {
    return false
  }

  // Only redirect when localStorage is writable so restricted browsers never loop.
  if (!App.storage_available || !App.save_storage()) {
    return false
  }

  window.location.replace(`/welcome`)
  return true
}

// Create a per-setting debouncer that tracks pending changes so closing Settings can flush them.
App.create_setting_debouncer = (fn, delay = App.settings_delay) => {
  let pending = false

  let debouncer = App.create_debouncer(() => {
    pending = false
    fn()
  }, delay)

  return {
    call: () => {
      pending = true
      debouncer.call()
    },
    flush: () => {
      if (pending) {
        pending = false
        debouncer.now()
      }
    },
    now: () => {
      pending = false
      debouncer.now()
    },
  }
}

App.show_settings = () => {
  let created = App.msg_settings !== undefined

  if (!created) {
    App.make_msg(`settings`, `Settings`)
  }

  App.msg_settings.show()

  if (created) {
    let select = DOM.el(`#settings_theme`)
    let font_size = DOM.el(`#settings_font_size`)
    let font_family = DOM.el(`#settings_font_family`)

    if (select) {
      select.value = App.get_saved_theme() || App.theme
    }

    if (font_size) {
      font_size.value = App.sanitize_font_size(App.get_setting(`font_size`, App.font_size))
    }

    if (font_family) {
      font_family.value = App.get_setting(`font_family`, App.font_family)
    }
  }

  if (!created) {
    let select = DOM.el(`#settings_theme`)

    for (let [i, theme] of App.themes.entries()) {
      let option = DOM.create(`option`)
      option.value = theme[0]
      option.textContent = theme[1]
      select.appendChild(option)
      let desc = DOM.create(`option`, `info_option`)
      desc.value = ``
      desc.textContent = theme[2]
      desc.disabled = true
      select.appendChild(desc)

      if (i < App.themes.length - 1) {
        let hr = DOM.create(`hr`)
        select.append(hr)
      }
    }

    select.value = App.get_saved_theme() || App.theme
    let font_size = DOM.el(`#settings_font_size`)
    font_size.value = App.sanitize_font_size(App.get_setting(`font_size`, App.font_size))
    let font_family = DOM.el(`#settings_font_family`)
    font_family.value = App.get_setting(`font_family`, App.font_family)

    function apply_theme() {
      let value = select.value

      if (!value) {
        return
      }

      App.set_theme(value)

      if (App.theme_colors && App.theme_colors[value]) {
        App.apply_theme_colors(App.theme_colors[value])
      }
    }

    function apply_font_size() {
      let value = App.sanitize_font_size(font_size.value)
      font_size.value = value
      App.save_setting(`font_size`, value)
      App.set_css_var(`font_size`, `${value}px`)
    }

    function apply_font_family() {
      let value = font_family.value.trim() || App.font_family || `sans-serif`
      font_family.value = value
      App.save_setting(`font_family`, value)
      App.set_css_var(`font_family`, value)
    }

    let theme_debouncer = App.create_setting_debouncer(apply_theme, App.settings_delay)
    let font_size_debouncer = App.create_setting_debouncer(apply_font_size, App.settings_delay)
    let font_family_debouncer = App.create_setting_debouncer(apply_font_family, App.settings_delay)

    function flush_settings() {
      theme_debouncer.flush()
      font_size_debouncer.flush()
      font_family_debouncer.flush()
    }

    App.msg_settings.options.after_close = flush_settings

    DOM.ev(select, `change`, () => {
      theme_debouncer.call()
    })

    App.cycle_select(`theme`, () => {
      theme_debouncer.call()
    })

    DOM.ev(`#settings_theme_picker`, `click`, () => {
      flush_settings()

      if (window.location.pathname === `/welcome`) {
        App.msg_settings.close()
        return
      }

      let next = encodeURIComponent(`${window.location.pathname}${window.location.search}`)
      App.location(`/welcome?from=settings&next=${next}`)
    })

    DOM.ev(font_size, `input`, () => {
      font_size_debouncer.call()
    })

    DOM.ev(font_size, `blur`, () => {
      font_size_debouncer.flush()
    })

    DOM.ev(font_size, `keydown`, (e) => {
      if (e.key === `Enter`) {
        font_size_debouncer.now()
      }
    })

    let fs_cycles = []

    for (let i = App.min_font_size; i <= App.max_font_size; i += 1) {
      fs_cycles.push(String(i))
    }

    App.register_cycle(fs_cycles, `font_size`, false, () => {
      font_size_debouncer.call()
    })

    DOM.ev(font_family, `input`, () => {
      font_family_debouncer.call()
    })

    DOM.ev(font_family, `blur`, () => {
      font_family_debouncer.flush()
    })

    DOM.ev(font_family, `keydown`, (e) => {
      if (e.key === `Enter`) {
        font_family_debouncer.now()
      }
    })

    let ff_cycles = [
      `serif`,
      `sans-serif`,
      `monospace`,
      `cursive`,
      `fantasy`,
    ]

    App.register_cycle(ff_cycles, `font_family`, true, () => {
      font_family_debouncer.call()
    })

    DOM.ev(`#settings_edit_name`, `click`, () => {
      App.edit_name()
    })

    DOM.ev(`#settings_edit_password`, `click`, () => {
      App.edit_password()
    })

    DOM.ev(`#settings_edit_otp`, `click`, () => {
      App.show_otp_settings()
    })

    App.register_default_setting(`font_size`, `18`, () => {
      font_size_debouncer.call()
    })

    App.register_default_setting(`font_family`, `sans-serif`, () => {
      font_family_debouncer.call()
    })
  }
}

App.register_cycle = (cycles, name, wrap = true, on_change = null) => {
  let prev = DOM.el(`#settings_${name}_prev`)
  let next = DOM.el(`#settings_${name}_next`)
  let el = DOM.el(`#settings_${name}`)
  let item = el.closest(`.settings_item`)

  function action(dir) {
    let current = el.value
    let index = cycles.indexOf(current)

    if (dir === `next`) {
      index += 1
    }
    else if (dir === `prev`) {
      index -= 1
    }

    if (wrap) {
      if (index < 0) {
        index = cycles.length - 1
      }
      else if (index >= cycles.length) {
        index = 0
      }
    }
    else if ((index < 0) || (index >= cycles.length)) {
      return
    }

    el.value = cycles[index]

    if (on_change) {
      on_change(el.value)
    }
    else {
      App.save_setting(name, el.value)
    }
  }

  DOM.ev(prev, `click`, () => {
    action(`prev`)
  })

  DOM.ev(next, `click`, () => {
    action(`next`)
  })

  DOM.ev(item, `wheel`, (e) => {
    action(e.deltaY < 0 ? `next` : `prev`)
    e.preventDefault()
  })
}

App.cycle_select = (name, on_change = null) => {
  let select = DOM.el(`#settings_${name}`)

  DOM.ev(select, `wheel`, (e) => {
    let cycles = Array.from(select.options)
      .filter(o => !o.disabled)
      .map(option => option.value)

    if (cycles.length < 2) {
      return
    }

    let current = select.value
    let index = cycles.indexOf(current)
    let dir = e.deltaY < 0 ? `prev` : `next`

    if (dir === `next`) {
      index += 1
    }
    else if (dir === `prev`) {
      index -= 1
    }

    if ((index < 0) || (index >= cycles.length)) {
      return
    }

    select.value = cycles[index]

    if (on_change) {
      on_change(select.value)
    }
    else {
      App.set_theme(select.value)
    }

    e.preventDefault()
  })
}

App.set_theme = (value) => {
  App.save_setting(`theme`, value)
  let select = DOM.el(`#settings_theme`)

  if (select && (select.value !== value)) {
    select.value = value
  }
}

App.sanitize_font_size = (value) => {
  let num = parseInt(String(value).trim(), 10)

  if (isNaN(num)) {
    num = parseInt(App.font_size, 10) || 18
  }

  if (num < App.min_font_size) {
    num = App.min_font_size
  }
  else if (num > App.max_font_size) {
    num = App.max_font_size
  }

  return String(num)
}

App.register_default_setting = (name, value, on_change = null) => {
  DOM.ev(`#settings_label_${name}`, `middle_click`, (e) => {
    DOM.el(`#settings_${name}`).value = value

    if (on_change) {
      on_change(value)
    }
    else {
      App.save_setting(name, value)
    }
  })
}

App.theme_css_vars = [
  `background_color`,
  `accent_color`,
  `accent_color_text`,
  `text_color`,
  `link_color`,
  `frame_color`,
  `button_border`,
  `button_background_color_1`,
  `button_background_color_2`,
  `button_background_color_3`,
  `button_text_color`,
  `alt_color`,
  `highlight_color`,
  `modal_background`,
  `contrast_background`,
]

// Return true when an "R, G, B" string represents a dark color (matches server is_dark_rgb).
App.is_dark_rgb = (rgb_str) => {
  if (!rgb_str) {
    return true
  }

  let parts = String(rgb_str).split(`,`).map(p => parseInt(p.trim(), 10))

  if ((parts.length !== 3) || parts.some(Number.isNaN)) {
    return true
  }

  let luminance = (0.299 * parts[0]) + (0.587 * parts[1]) + (0.114 * parts[2])
  return luminance < 140
}

// Return the active theme's color map, falling back to the server default.
App.get_theme_colors = (key = null) => {
  if (!App.theme_colors) {
    return null
  }

  let theme_key = key || App.get_saved_theme() || App.theme
  return App.theme_colors[theme_key] || App.theme_colors[App.theme] || null
}

// Return the Ace editor theme path matching the given (or active) theme tone.
App.get_ace_theme = (colors = null) => {
  let active_colors = colors || App.get_theme_colors()
  let dark = App.is_dark_rgb(active_colors && active_colors.background_color)
  return dark ? `ace/theme/tomorrow_night_eighties` : `ace/theme/github_light_default`
}

// Sync the open Ace editor instance, if any, with the given (or active) theme colors.
App.sync_ace_theme = (colors = null) => {
  if (!App.editor) {
    return
  }

  App.editor.setTheme(App.get_ace_theme(colors))
}

App.apply_theme_colors = (colors) => {
  if (!colors) {
    return
  }

  App.set_css_var(`background_color`, `rgb(${colors.background_color})`)
  App.set_css_var(`accent_color`, `rgb(${colors.accent_color})`)
  App.set_css_var(`accent_color_text`, `rgb(${colors.accent_color_text})`)
  App.set_css_var(`text_color`, `rgb(${colors.text_color})`)
  App.set_css_var(`link_color`, `rgb(${colors.link_color})`)
  App.set_css_var(`frame_color`, `rgba(${colors.text_color}, 0.5)`)
  App.set_css_var(`button_border`, `rgba(${colors.text_color}, 0.25)`)
  App.set_css_var(`button_background_color_1`, `rgb(${colors.button_background_color_1})`)
  App.set_css_var(`button_background_color_2`, `rgb(${colors.button_background_color_2})`)
  App.set_css_var(`button_background_color_3`, `rgb(${colors.button_background_color_3})`)
  App.set_css_var(`button_text_color`, `rgb(${colors.button_text_color})`)
  App.set_css_var(`alt_color`, `rgb(${colors.alt_color})`)
  App.set_css_var(`highlight_color`, `rgba(${colors.text_color}, 0.2)`)
  App.set_css_var(`modal_background`, `rgba(${colors.background_color}, 0.8)`)
  App.set_css_var(`contrast_background`, `rgba(${colors.text_color}, 0.1)`)
  App.sync_ace_theme(colors)
}

App.themes_demo = async (args = {}) => {
  if (App.themes_demo_running) {
    App.print_error(`Themes demo is already running`)
    return
  }

  if (typeof args === `number`) {
    args = {delay: args}
  }

  let def_args = {
    delay: 5,
    step_delay: 250,
    save: `zip`,
    filename: `themes_demo.zip`,
  }

  App.fill_def_args(def_args, args)

  if (!navigator.mediaDevices || !navigator.mediaDevices.getDisplayMedia) {
    App.print_error(`Screen capture requires Chrome on localhost or HTTPS`)
    return
  }

  let themes = (App.themes || []).filter(t => App.theme_colors && App.theme_colors[t[0]])

  if (!themes.length) {
    App.print_error(`No themes available to capture`)
    return
  }

  function sleep(ms) {
    return new Promise(resolve => setTimeout(resolve, ms))
  }

  function next_frame() {
    return new Promise(resolve => requestAnimationFrame(() => resolve()))
  }

  function wait_video_frame(video, timeout_ms) {
    if (typeof video.requestVideoFrameCallback !== `function`) {
      return sleep(timeout_ms)
    }

    return new Promise((resolve) => {
      let done = false

      let timer = setTimeout(() => {
        if (!done) {
          done = true
          resolve()
        }
      }, timeout_ms)

      video.requestVideoFrameCallback(() => {
        if (!done) {
          done = true
          clearTimeout(timer)
          resolve()
        }
      })
    })
  }

  function download_blob(blob, filename) {
    let url = URL.createObjectURL(blob)
    let a = DOM.create(`a`)
    a.href = url
    a.download = filename
    document.body.appendChild(a)
    a.click()
    a.remove()

    setTimeout(() => {
      URL.revokeObjectURL(url)
    }, 5000)
  }

  let root_style = document.documentElement.style
  let saved_vars = {}

  for (let name of App.theme_css_vars) {
    saved_vars[name] = root_style.getPropertyValue(`--${name}`)
  }

  let stream

  try {
    stream = await navigator.mediaDevices.getDisplayMedia({
      video: {
        displaySurface: `browser`,
        cursor: `never`,
      },
      audio: false,
      preferCurrentTab: true,
      selfBrowserSurface: `include`,
      surfaceSwitching: `exclude`,
    })
  }
  catch (err) {
    App.print_info(`Themes demo cancelled`)
    return
  }

  App.themes_demo_running = true
  let track = stream.getVideoTracks()[0]
  let stopped = false

  if (track) {
    track.addEventListener(`ended`, () => {
      stopped = true
    })
  }

  let video = DOM.create(`video`)
  video.muted = true
  video.playsInline = true
  video.srcObject = stream
  let style_el
  let captures = []

  try {
    if (video.readyState < 2) {
      await new Promise((resolve) => {
        video.onloadedmetadata = resolve
      })
    }

    await video.play()
    let delay_sec = Math.max(0, Number(args.delay) || 0)
    let delay_ms = Math.round(delay_sec * 1000)
    let step_delay = Math.max(50, Number(args.step_delay) || 250)

    if (delay_ms > 0) {
      App.print_info(`Themes demo: close the console now! Starting in ${delay_sec}s...`)
      let end_time = Date.now() + delay_ms

      while (Date.now() < end_time) {
        if (stopped || (track && (track.readyState !== `live`))) {
          break
        }

        await sleep(Math.min(100, end_time - Date.now()))
      }
    }

    style_el = DOM.create(`style`)
    style_el.id = `themes_demo_no_transition`
    style_el.textContent = `*, *::before, *::after { transition: none !important; }`
    document.head.appendChild(style_el)
    let canvas = DOM.create(`canvas`)
    let ctx = canvas.getContext(`2d`)

    for (let theme of themes) {
      if (stopped || (track && (track.readyState !== `live`))) {
        App.print_info(`Themes demo stopped early`)
        break
      }

      let key = theme[0]
      App.apply_theme_colors(App.theme_colors[key])
      await next_frame()
      await next_frame()
      await sleep(step_delay)
      await wait_video_frame(video, 200)

      if ((video.videoWidth === 0) || (video.videoHeight === 0)) {
        continue
      }

      if ((canvas.width !== video.videoWidth) || (canvas.height !== video.videoHeight)) {
        canvas.width = video.videoWidth
        canvas.height = video.videoHeight
      }

      ctx.drawImage(video, 0, 0, canvas.width, canvas.height)

      let blob = await new Promise((resolve) => {
        canvas.toBlob(resolve, `image/png`)
      })

      if (blob) {
        captures.push({
          key,
          filename: `${key}.png`,
          blob,
        })

        App.print_info(`Captured ${captures.length}/${themes.length}: ${key}.png`)
      }
    }
  }
  finally {
    for (let t of stream.getTracks()) {
      t.stop()
    }

    video.srcObject = null

    if (style_el) {
      style_el.remove()
    }

    for (let name of App.theme_css_vars) {
      if (saved_vars[name]) {
        root_style.setProperty(`--${name}`, saved_vars[name])
      }
      else {
        root_style.removeProperty(`--${name}`)
      }
    }

    App.sync_ace_theme()
    App.themes_demo_running = false
  }

  if (!captures.length) {
    App.print_error(`No screenshots were captured`)
    return
  }

  async function save_zip() {
    zip.configure({
      useWebWorkers: false,
    })

    let writer = new zip.ZipWriter(new zip.BlobWriter(`application/zip`))

    for (let item of captures) {
      await writer.add(item.filename, new zip.BlobReader(item.blob), {level: 0})
    }

    let zip_blob = await writer.close()
    download_blob(zip_blob, args.filename)
    App.popmsg(`Saved ${captures.length} theme screenshots to ${args.filename}`)
  }

  if (args.save === `files`) {
    for (let item of captures) {
      download_blob(item.blob, item.filename)
      await sleep(200)
    }

    App.popmsg(`Downloaded ${captures.length} theme screenshots`)
  }
  else if ((args.save === `folder`) && (typeof window.showDirectoryPicker === `function`)) {
    App.confirmbox({
      message: `Captured ${captures.length} themes. Choose a folder to save the PNG files`,
      yes: `Choose Folder`,
      no: `Save as Zip`,
      callback_yes: async () => {
        try {
          let dir = await window.showDirectoryPicker({mode: `readwrite`})

          for (let item of captures) {
            let handle = await dir.getFileHandle(item.filename, {create: true})
            let writable = await handle.createWritable()
            await writable.write(item.blob)
            await writable.close()
          }

          App.popmsg(`Saved ${captures.length} PNG files to "${dir.name}"`)
        }
        catch (err) {
          if (err && (err.name !== `AbortError`)) {
            App.print_error(err)
            await save_zip()
          }
        }
      },
      callback_no: async () => {
        await save_zip()
      },
    })
  }
  else {
    await save_zip()
  }
}