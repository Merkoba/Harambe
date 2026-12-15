App.ls_storage = `storage_v1`
App.corner_msg_delay = 6200
App.SECOND = 1000
App.MINUTE = App.SECOND * 60
App.HOUR = App.MINUTE * 60
App.DAY = App.HOUR * 24
App.MONTH = App.DAY * 30
App.YEAR = App.DAY * 365
App.DECADE = App.YEAR * 10
App.CENTURY = App.YEAR * 100
App.MILLENNIUM = App.YEAR * 1000
App.double_tap_delay = 300
App.LETTERS = [`a`, `b`, `c`, `d`, `e`, `f`, `g`, `h`, `i`, `j`, `k`, `l`, `m`, `n`, `o`, `p`, `q`, `r`, `s`, `t`, `u`, `v`, `w`, `x`, `y`, `z`]

// SECURITY: The app's own requests go through this private reference to the
// browser's fetch. Flash posts replace window.fetch with a restricted version
// (see App.restrict_flash_network), which must not affect the app itself.
App.fetch = window.fetch.bind(window)

App.media_types = [
  `video`,
  `image`,
  `audio`,
  `text`,
  `doc`,
  `talk`,
  `url`,
  `flash`,
  `zip`,
]

App.startup = () => {
  App.get_storage()
  App.apply_saved_settings()

  if (App.maybe_redirect_to_welcome()) {
    return
  }

  App.setup_keyboard()
  App.setup_mouse()
  App.start_double_tap()

  DOM.ev(document, `DOMContentLoaded`, () => {
    if (App.init) {
      App.init()
      App.check_cmd()
    }
  })
}

App.setup_keyboard = () => {
  DOM.ev(document, `keydown`, (e) => {
    if (App.settings_open()) {
      return
    }

    let n = -1

    if (e.code.startsWith(`Digit`)) {
      n = parseInt(e.code.replace(`Digit`, ``), 10)
    }
    else if (e.code.startsWith(`Numpad`)) {
      n = parseInt(e.code.replace(`Numpad`, ``), 10)
    }
    else if (e.code.startsWith(`Key`)) {
      let letter = e.code.replace(`Key`, ``).toLowerCase()

      if ((letter >= `a`) && (letter <= `z`)) {
        n = 10 + App.LETTERS.indexOf(letter)
      }
    }

    if (e.key === `Enter`) {
      if (Popmsg.instance && Popmsg.instance.msg.is_open()) {
        let now = Date.now()

        if ((now - Popmsg.instance.date) > 100) {
          e.preventDefault()
          Popmsg.instance.msg.close()
        }
      }
      else if (Confirmbox.instance && Confirmbox.instance.msg.is_open()) {
        e.preventDefault()
        Confirmbox.instance.action()
      }
      else if (App.any_modal_open(`higher`)) {
        let pmt = Promptext.instance

        if (pmt && pmt.is_open()) {
          if (pmt.args.multi) {
            if (e.shiftKey || e.ctrlKey) {
              pmt.submit(e.shiftKey || e.ctrlKey)
              e.preventDefault()
            }
          }
          else {
            pmt.submit(e.shiftKey || e.ctrlKey)
            e.preventDefault()
          }
        }
        else {
          let selected = App.explore_open() ? App.get_selected_explore_overview() : null

          if (selected) {
            e.preventDefault()

            if (e.shiftKey || e.ctrlKey) {
              App.auxclick(selected)
            }
            else {
              selected.click()
            }
          }
          else if (!App.explore_overview_visible()) {
            let content = Msg.msg.highest_instance().content
            let dialog = DOM.el(`.dialog_container`, content)

            if (dialog) {
              let first = DOM.el(`.aero_button`, dialog)

              if (first) {
                e.preventDefault()
                first.click()
              }
            }
          }
        }
      }
      else if (App.is_upload) {
        if (e.ctrlKey && !e.shiftKey) {
          App.submit_form()
          e.preventDefault()
        }
      }
    }
    else if (e.key === `Escape`) {
      if (App.icons_open && App.icons_open()) {
        App.esc_icons()
        e.preventDefault()
        e.stopImmediatePropagation()
      }
      else if (App.any_modal_open()) {
        App.close_modals()
      }
    }
    else if (e.key === `Backspace`) {
      if (App.input_focused()) {
        return
      }

      let pmt = Promptext.instance

      if (pmt && pmt.is_open()) {
        return
      }

      if (App.current_msg) {
        let msg = App[App.current_msg]

        if (msg && msg.is_open()) {
          App.menu_go_back(App.current_msg)
          msg.close()
        }
      }
    }
    else if (!isNaN(n) && (n > -1)) {
      // Don't hijack browser/OS shortcuts (Ctrl+C, Ctrl+1...) or typing in a field
      if (e.ctrlKey || e.altKey || e.metaKey || App.input_focused()) {
        return
      }

      if (App.any_modal_open()) {
        let content = Msg.msg.highest_instance().content
        let dialog = DOM.el(`.dialog_container`, content)

        if (dialog) {
          let buttons = DOM.els(`.aero_button`, dialog).filter(b => !b.closest(`.hidden`))

          if ((n >= 1) && (n <= buttons.length)) {
            e.preventDefault()

            if (e.shiftKey) {
              App.auxclick(buttons[n - 1])
            }
            else {
              buttons[n - 1].click()
            }
          }
        }
      }
      else if (App.multimedia_embed() && !App.input_focused()) {
        App.video_percentage(n)
      }
    }
    else if (e.key === `ArrowUp`) {
      if (App.explore_open() && App.no_mod(e) && !e.altKey && !e.metaKey && App.move_explore_overview(e.key)) {
        e.preventDefault()
      }
      else if (App.is_post()) {
        if (App.image_expanded) {
          App.scroll_modal_up()
        }
        else if (App.msg_image && App.msg_image.is_open()) {
          App.expand_modal_image()
        }
      }
    }
    else if (e.key === `ArrowDown`) {
      if (App.explore_open() && App.no_mod(e) && !e.altKey && !e.metaKey && App.move_explore_overview(e.key)) {
        e.preventDefault()
      }
      else if (App.is_post()) {
        if (App.image_expanded) {
          App.scroll_modal_down()
        }
        else if (App.msg_image && App.msg_image.is_open()) {
          App.expand_modal_image()
        }
      }
    }
    else if ((e.key === `ArrowLeft`) || (e.key === `ArrowRight`)) {
      if (App.explore_open() && App.no_mod(e) && !e.altKey && !e.metaKey && App.move_explore_overview(e.key)) {
        e.preventDefault()
      }
      else if (App.is_post() && App.modal_image_open() && App.no_mod(e) && !e.altKey && !e.metaKey && !App.input_focused()) {
        e.preventDefault()

        if (!e.repeat && App.image_rotate) {
          let direction = e.key === `ArrowRight` ? `clockwise` : `counterclockwise`
          App.image_rotate(direction, false)
        }
      }
    }
    else if ((e.code === `Space`) || (e.key === ` `)) {
      if (App.explore_open() && App.show_overview && App.no_mod(e) && !e.altKey && !e.metaKey) {
        e.preventDefault()

        if (!e.repeat) {
          App.reroll_explore_overview()
        }
      }
    }
  })
}

App.setup_mouse = () => {
  DOM.ev(document, `mousedown`, (e) => {
    if (e.button === 1) {
      e.preventDefault()
    }
  })
}

App.singplural = (what, length) => {
  if (length === 1) {
    return what
  }

  return `${what}s`
}

App.shuffle_array = (array) => {
  for (let i = array.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [array[i], array[j]] = [array[j], array[i]]
  }

  return array
}

App.copy_to_clipboard = (text) => {
  if (navigator.clipboard && navigator.clipboard.writeText) {
    return navigator.clipboard.writeText(text)
  }

  return new Promise((resolve, reject) => {
    let textarea = DOM.create(`textarea`)
    textarea.value = text
    textarea.style.position = `fixed`
    textarea.style.opacity = `0`
    document.body.appendChild(textarea)
    textarea.select()

    try {
      let ok = document.execCommand(`copy`)
      textarea.remove()

      if (ok) {
        resolve()
      }
      else {
        reject(new Error(`Copy failed`))
      }
    }
    catch (err) {
      textarea.remove()
      reject(err)
    }
  })
}

App.select_all = (el) => {
  let selection = window.getSelection()
  let range = document.createRange()
  range.selectNodeContents(el)
  selection.removeAllRanges()
  selection.addRange(range)
}

// Whether single-file magic applies to this file's type, using the server's
// magic_*_ignore lists (e.g. "jpeg" ignores image/jpeg) so client and server agree
App.magic_accepts = (what, file) => {
  let ignore = (App.magic_ignore && App.magic_ignore[what]) || []
  return !ignore.some(sub => file.type === `${what}/${sub}`)
}

App.is_lossless_image = (file) => {
  return App.is_image(file) && App.magic_accepts(`image`, file)
}

App.is_lossless_audio = (file) => {
  return App.is_audio(file) && App.magic_accepts(`audio`, file)
}

App.is_lossless_video = (file) => {
  return App.is_video(file) && App.magic_accepts(`video`, file)
}

App.is_image = (file, include_gif = true) => {
  if (!file.type.startsWith(`image/`)) {
    return false
  }

  return include_gif || (file.type !== `image/gif`)
}

App.is_audio = (file) => {
  return file.type.startsWith(`audio/`)
}

App.is_video = (file) => {
  return file.type.startsWith(`video/`)
}

App.set_css_var = (name, value) => {
  document.documentElement.style.setProperty(`--${name}`, value)
}

App.get_css_var = (name) => {
  let value = getComputedStyle(document.documentElement).getPropertyValue(`--${name}`)

  if (value) {
    return value.trim()
  }
}

App.print_info = (msg) => {
  // eslint-disable-next-line no-console
  console.log(msg)
}

App.print_error = (msg) => {
  // eslint-disable-next-line no-console
  console.log(`Error: ${msg}`)
}

// Start media playback; play() rejects when the browser blocks it, which is not an app error
App.play_video = (video) => {
  let result = video.play()

  if (result && result.catch) {
    result.catch((err) => App.print_error(err))
  }
}

App.contains_url = (text) => {
  let tlds = [
    `com`, `org`, `net`, `io`, `me`,
    `tv`, `gov`, `edu`, `info`, `co`,
  ]

  return text.match(/(https?:\/\/|www\.)\S+/gi) ||
  text.match(new RegExp(`\\b\\w+\\.(${tlds.join(`|`)})\\b`, `gi`))
}

App.prompt_text = (args = {}) => {
  new Promptext(args)
}

App.popmsg = (message, callback) => {
  new Popmsg(message, callback)
}

App.pophtml = (message, callback) => {
  new Popmsg(message, callback, true)
}

App.remove_multiple_empty_lines = (s) => {
  return s.replace(/\r\n?/g, `\n`).replace(/\n\s*\n/g, `\n\n`)
}

App.capitalize = (s) => {
  return s.charAt(0).toUpperCase() + s.slice(1)
}

App.fill_def_args = (def, args) => {
  for (let key in def) {
    if ((args[key] === undefined) && (def[key] !== undefined)) {
      args[key] = def[key]
    }
  }
}

App.confirmbox = (args = {}) => {
  new Confirmbox(args)
}

App.regex_u = (c, n) => {
  return `${c}{${n}}`
}

App.regex_t = (c, n) => {
  let u = App.regex_u(c, n)
  return `(?:(?!${u}|\\s).)`
}

App.regex_t2 = (c, n) => {
  let u = App.regex_u(c, n)
  return `(?:(?!${u}).)`
}

App.char_regex_1 = (char, n = 1) => {
  let c = App.escape_regex(char)
  let u = App.regex_u(c, n)
  let t = App.regex_t(c, n)
  let t2 = App.regex_t2(c, n)
  let regex = `${u}(${t}${t2}*${t}|${t})${u}`
  return new RegExp(regex, `g`)
}

App.char_regex_2 = (char, n = 1) => {
  let c = App.escape_regex(char)
  let u = App.regex_u(c, n)
  let t = App.regex_t(c, n)
  let regex = `(?:^|\\s)${u}(${t}.*?${t}|${t})${u}(?:$|\\s)`
  return new RegExp(regex, `g`)
}

App.char_regex_3 = (char, n = 1) => {
  let c = App.escape_regex(char)
  let u = App.regex_u(c, n)
  let t2 = App.regex_t2(c, n)
  let regex = `${u}(${t2}+)${u}`
  return new RegExp(regex, `g`)
}

App.to_bold = (text) => {
  return `<span class="md_highlight">${text}</span>`
}

App.parse_markdown = (text) => {
  let placeholders = []
  text = App.parse_hr(text)
  text = App.parse_backticks(text, placeholders)

  function action(regex, func, full = false) {
    // Single-pass replace avoids issues when identical substrings appear multiple times
    // and prevents cascading index drift while we mutate `text`.
    text = text.replace(regex, (match, g1) => {
      if (full) {
        return func(match)
      }

      return func(g1)
    })
  }

  action(App.char_regex_3(`"`), App.to_bold, true)
  action(App.char_regex_3(`\``), App.to_bold)
  action(App.char_regex_1(`*`, 2), App.to_bold)
  action(App.char_regex_1(`*`), App.to_bold)
  action(App.char_regex_2(`_`, 2), App.to_bold)
  action(App.char_regex_2(`_`), App.to_bold)

  // 2. Restore placeholders
  placeholders.forEach((html, index) => {
    // We use %%CODEBLOCK${index}%% to avoid conflict with markdown characters like _ or *
    text = text.replace(`%%CODEBLOCK${index}%%`, () => html)
  })

  return text
}

App.parse_hr = (text) => {
  let hr_regex = /^\s*---\s*$/gm

  text = text.replace(hr_regex, (match, g1) => {
    return `<hr>`
  })

  return text
}

App.parse_backticks = (text, placeholders) => {
  // Regex Breakdown:
  // 1. (?:^|[\r\n]+)  -> Match start of string OR one or more newlines (eats all gaps above)
  // 2. [ \t]* -> Eat indentation
  // 3. ```            -> Start tag
  // 4. (\w*)          -> Language
  // 5. [^\n]*\n       -> Eat remainder of first line + newline
  // 6. ([\s\S]*?)     -> Content
  // 7. ```            -> End tag
  // 8. [ \t]* -> Eat trailing indentation
  // 9. (?:[\r\n]+|$)  -> Match one or more newlines OR end of string (eats all gaps below)
  let code_regex = /(?:^|[\r\n]+)[ \t]*```(\w*)[^\n]*\n([\s\S]*?)```[ \t]*(?:[\r\n]+|$)/g

  text = text.replace(code_regex, (match, lang, content) => {
    let css_class = `snippet`

    if (lang && (lang !== ``)) {
      css_class = `snippet ${lang}`
    }

    // Clean content newlines
    content = content.replace(/^\n/, ``).replace(/\n$/, ``)

    let html = `<div class="${css_class}">${content}</div>`
    placeholders.push(html)

    // IMPORTANT: We add a newline BEFORE the placeholder so the text above
    // doesn't fuse with the div if it was inline, but relying on block nature of div is usually enough.
    // For pre-wrap, returning just the placeholder is safest if we consumed the newlines.
    return `%%CODEBLOCK${placeholders.length - 1}%%`
  })

  return text
}

App.escape_regex = (s) => {
  return s.replace(/[^A-Za-z0-9]/g, `\\$&`)
}

App.create_debouncer = (func, delay) => {
  if (typeof func !== `function`) {
    App.print_error(`Invalid debouncer function`)
    return
  }

  if ((typeof delay !== `number`) || (delay < 1)) {
    App.print_error(`Invalid debouncer delay`)
    return
  }

  let timer
  let obj = {}

  function clear() {
    clearTimeout(timer)
    timer = undefined
  }

  function run(...args) {
    func(...args)
  }

  obj.call = (...args) => {
    clear()

    timer = setTimeout(() => {
      run(...args)
    }, delay)
  }

  obj.call_2 = (...args) => {
    if (timer) {
      return
    }

    obj.call(...args)
  }

  obj.now = (...args) => {
    clear()
    run(...args)
  }

  obj.cancel = () => {
    clear()
  }

  return obj
}

App.REVERB_LEVEL_NAMES = [`low`, `mid`, `high`]

// Returns true when the given string is a supported reverb preset key.
App.is_reverb_level = (level) => {
  return App.REVERB_LEVEL_NAMES.includes(level)
}

// Formats a numeric playback rate with up to two decimals and no trailing zeroes.
App.format_playback_rate = (rate) => {
  return rate.toFixed(2).replace(/\.?0+$/, ``)
}

// Parses a reverb effect parameter, returning a valid level or empty string.
App.parse_effect_reverb = (raw) => {
  if ((raw === null) || (raw === undefined)) {
    return ``
  }

  let reverb_val = String(raw).trim().toLowerCase()

  if (App.is_reverb_level(reverb_val)) {
    return reverb_val
  }

  if ([`1`, `true`, `on`, `medium`].includes(reverb_val)) {
    return `mid`
  }

  return ``
}

// Parses and clamps a speed or pitch parameter, returning null if invalid or default.
App.parse_effect_rate = (raw) => {
  if ((raw === null) || (raw === undefined)) {
    return null
  }

  let trimmed = String(raw).trim()

  if (!trimmed) {
    return null
  }

  let rate = Number(trimmed)

  if (!Number.isFinite(rate)) {
    return null
  }

  rate = Math.max(0.1, Math.min(10, rate))
  rate = Math.round(rate * 100) / 100

  if (Math.abs(rate - 1.0) < 0.001) {
    return null
  }

  return rate
}

// Parses a timestamp parameter in seconds, returning null if invalid or non-positive.
App.parse_effect_time = (raw) => {
  if ((raw === null) || (raw === undefined)) {
    return null
  }

  let trimmed = String(raw).trim()

  if (!trimmed) {
    return null
  }

  let seconds = Number(trimmed)

  if (!Number.isFinite(seconds) || (seconds <= 0)) {
    return null
  }

  return Math.round(seconds * 100) / 100
}

// Parses a bass or treble EQ parameter, returning boost, cut, or empty string.
App.parse_effect_eq = (raw) => {
  if ((raw === null) || (raw === undefined)) {
    return ``
  }

  let eq_val = String(raw).trim().toLowerCase()

  if ((eq_val === `boost`) || (eq_val === `cut`)) {
    return eq_val
  }

  return ``
}

// Formats a timestamp in seconds as M:SS or H:MM:SS for cmd link labels.
App.format_cmd_time = (seconds) => {
  let total = Math.max(0, Math.floor(seconds))
  let hrs = Math.floor(total / 3600)
  let mins = Math.floor((total % 3600) / 60)
  let secs = total % 60
  let secs_str = String(secs).padStart(2, `0`)

  if (hrs > 0) {
    let mins_str = String(mins).padStart(2, `0`)
    return `${hrs}:${mins_str}:${secs_str}`
  }

  return `${mins}:${secs_str}`
}

// Parses a cmd filter specification string into canonical effect values and display metadata.
App.parse_cmd_spec = (raw) => {
  if ((raw === null) || (raw === undefined)) {
    return null
  }

  let cleaned = String(raw).trim().replace(/^\?+/, ``)

  if (!cleaned) {
    return null
  }

  let lower = cleaned.toLowerCase()

  if ((lower === `reset`) || (lower === `normal`)) {
    return {
      reset: true,
      speed: null,
      pitch: null,
      reverb: ``,
      bass: ``,
      treble: ``,
      t: null,
      canonical: `reset`,
      live_key: ``,
      label: `Reset`,
    }
  }

  let raw_params = {}
  let pairs = cleaned.split(/[&,]/)

  for (let pair of pairs) {
    if (!pair) {
      continue
    }

    let eq_idx = pair.indexOf(`=`)

    if (eq_idx <= 0) {
      continue
    }

    let key = pair.slice(0, eq_idx).trim().toLowerCase()
    let val = pair.slice(eq_idx + 1).trim()

    if (key && val) {
      raw_params[key] = val
    }
  }

  let pitch = App.parse_effect_rate(raw_params.pitch)
  let speed = pitch !== null ? null : App.parse_effect_rate(raw_params.speed)
  let reverb = App.parse_effect_reverb(raw_params.reverb)
  let bass = App.parse_effect_eq(raw_params.bass)
  let treble = App.parse_effect_eq(raw_params.treble)
  let t = App.parse_effect_time(raw_params.t)
  let live_parts = []
  let label_parts = []

  if (pitch !== null) {
    let formatted = App.format_playback_rate(pitch)
    live_parts.push(`pitch=${formatted}`)
    label_parts.push(`Pitch ${formatted}x`)
  }
  else if (speed !== null) {
    let formatted = App.format_playback_rate(speed)
    live_parts.push(`speed=${formatted}`)
    label_parts.push(`Speed ${formatted}x`)
  }

  if (reverb) {
    live_parts.push(`reverb=${reverb}`)
    label_parts.push(`Reverb ${App.capitalize(reverb)}`)
  }

  if (bass) {
    live_parts.push(`bass=${bass}`)
    label_parts.push(`Bass ${App.capitalize(bass)}`)
  }

  if (treble) {
    live_parts.push(`treble=${treble}`)
    label_parts.push(`Treble ${App.capitalize(treble)}`)
  }

  let all_parts = live_parts.slice(0)

  if (t !== null) {
    all_parts.push(`t=${t}`)
    label_parts.push(`@ ${App.format_cmd_time(t)}`)
  }

  if (all_parts.length === 0) {
    return null
  }

  return {
    reset: false,
    speed,
    pitch,
    reverb,
    bass,
    treble,
    t,
    canonical: all_parts.join(`&`),
    live_key: live_parts.join(`&`),
    label: label_parts.join(` · `),
  }
}

App.replace_urls = (text) => {
  let here = window.location.origin
  let escaped_here = App.escape_regex(here)

  // Convert pasted effect URLs for the current media post into inline /cmd/ links.
  if (App.post && App.post.name && App.multimedia_embed()) {
    let escaped_name = App.escape_regex(App.post.name)
    let cmd_url_re = new RegExp(`${escaped_here}/post/${escaped_name}/?\\?([^\\s]+)`, `g`)

    text = text.replace(cmd_url_re, (match, raw_query) => {
      let trailing = ``
      let query = raw_query
      let punct_match = query.match(/([).,!?;:]+)$/)

      if (punct_match) {
        trailing = punct_match[1]
        query = query.slice(0, -trailing.length)
      }

      let parsed = App.parse_cmd_spec(query)

      if (parsed) {
        return `/cmd/${parsed.canonical}${trailing}`
      }

      return match
    })
  }

  let re = new RegExp(`${escaped_here}/post/([0-9A-Za-z_]+)/?(?:\\?.*)?$`, `gm`)
  text = text.replace(re, `/post/$1`)
  re = /https?:\/\/([a-z]{2,3})\.wikipedia\.org\/wiki\/([0-9A-Za-z_()#-]+)\/?$/gm
  text = text.replace(re, `/wiki/$2`)
  re = /https?:\/\/www\.youtube\.com\/watch\?v=([0-9A-Za-z_-]+)\/?$/gm
  text = text.replace(re, `/yt/$1`)
  re = /https?:\/\/youtu\.be\/([0-9A-Za-z_-]+)\/?$/gm
  text = text.replace(re, `/yt/$1`)
  re = /https?:\/\/github\.com\/([0-9A-Za-z_-]+)\/([0-9A-Za-z_-]+)\/?$/gm
  return text.replace(re, `/github/$1/$2`)
}

App.safe_html = (text) => {
  text = text.replace(/</g, `&lt;`)
  return text.replace(/>/g, `&gt;`)
}

App.safe_url = (url) => {
  try {
    let parsed = new URL(String(url || ``).trim())

    if ((parsed.protocol === `http:`) || (parsed.protocol === `https:`)) {
      return parsed.href
    }
  }
  catch (err) {
    return ``
  }

  return ``
}

App.text_html = (text, markdown = true, opts = {}) => {
  // Remove < and > to prevent XSS
  text = App.safe_html(text)

  // Markdown
  if (markdown) {
    text = App.parse_markdown(text)
  }

  // Internal posts
  let re = new RegExp(`/post/([0-9A-Za-z_]+)`, `gi`)
  text = text.replace(re, `<a href="/post/$1">Post: $1</a>`)

  // Wikipedia
  re = /\/wiki\/([0-9A-Za-z_()-]+)(#[0-9A-Za-z_()-]+)?\/?/gi

  text = text.replace(re, (match, g1, g2) => {
    let u = g1
    let s = decodeURIComponent(g1)

    if (g2) {
      u += g2
      s += decodeURIComponent(g2)
    }

    return `<a href="https://wikipedia.org/wiki/${u}">Wiki: ${s}</a>`
  })

  // YouTube
  re = /\/yt\/([0-9A-Za-z_-]+)\/?/gi
  text = text.replace(re, `<a href="https://www.youtube.com/watch?v=$1">YT: $1</a>`)

  // GitHub
  re = /\/github\/([0-9A-Za-z_-]+)\/([0-9A-Za-z_-]+)\/?/gi
  text = text.replace(re, `<a href="https://github.com/$1/$2">GH: $1/$2</a>`)

  // :image_names:
  re = /(^|[^\w:]):(\w+):(?!\w)/gi
  text = text.replace(re, `$1<img src="/static/icons/$2.gif" class="reaction_icon" title="$2">`)

  // Cmd filter links (rendered last so earlier link/icon regexes never touch generated HTML)
  if (!App.is_post() || App.multimedia_embed()) {
    re = /(^|[\s(>])\/cmd\/\??([a-z]+=[0-9a-z.]+(?:[&,][a-z]+=[0-9a-z.]+)*|reset|normal)(?=$|[\s)<.,!?;:])/gi

    text = text.replace(re, (match, prefix, raw_spec) => {
      let parsed = App.parse_cmd_spec(raw_spec)

      if (!parsed) {
        return match
      }

      let post_name = (opts && opts.post_name) || (App.post && App.post.name) || ``
      let href

      if (parsed.reset) {
        href = post_name ? `/post/${post_name}` : `#`
      }
      else {
        href = post_name ? `/post/${post_name}?${parsed.canonical}` : `?${parsed.canonical}`
      }

      let title = parsed.reset
        ? `Click to reset Cmd filters`
        : `Click to apply: ${parsed.label}`

      return `${prefix}<a href="${href}" class="cmd_link" data-cmd="${parsed.canonical}" data-cmd-live="${parsed.live_key}" title="${title}"><span class="cmd_link_label">${parsed.label}</span></a>`
    })
  }

  return text
}

App.set_msg_title = (msg, title, tooltip = ``) => {
  if (typeof msg === `string`) {
    msg = App[`msg_${msg}`]
  }

  if (!msg) {
    return
  }

  if (title instanceof Element) {
    msg.set_title(title)
    return
  }

  let el = DOM.create(`span`, `menu_title`)
  el.textContent = (title || ``).toString()

  if (tooltip) {
    el.title = tooltip
  }

  msg.set_title(el)
}

App.make_msg = (name, title = ``, tooltip = ``) => {
  let msg_name = `msg_${name}`

  if (App[msg_name]) {
    if (title) {
      App.set_msg_title(App[msg_name], title, tooltip)
    }

    return App[msg_name]
  }

  let enable_titlebar = Boolean(title)

  App[msg_name] = Msg.factory({
    enable_titlebar,
    window_x: `floating_right`,
    center_titlebar: true,
    after_show: () => {
      App.current_msg = msg_name
    },
  })

  App[msg_name].set(DOM.el(`#template_${name}`).innerHTML)

  if (title) {
    App.set_msg_title(App[msg_name], title, tooltip)
  }

  return App[msg_name]
}

App.bind_button = (args = {}) => {
  let def_args = {
    icon: ``,
    close: true,
    mclose: true,
    close_all: false,
    class: ``,
    title: ``,
  }

  App.fill_def_args(def_args, args)
  let name = args.what.match(/^(.*?)_opts/)[1]
  let msg_name = `msg_${name}`
  let el = DOM.el(`#${args.what}`)

  if (!el) {
    return
  }

  let btn_cls = ``

  if (args.class) {
    btn_cls = App.cleanlist(args.class)
  }

  let c = DOM.el(`.dialog_container`, App[msg_name].content)
  let btns = DOM.els(`.aero_button`, c)
  let numbers

  if (btns.length > 30) {
    numbers = false
  }
  else {
    numbers = true
  }

  let index = btns.indexOf(el)
  let otext = el.textContent
  el.textContent = ``
  let text = DOM.create(`div`, `aero_text`)
  let text_label = DOM.create(`div`, `button_text_label`)
  text_label.textContent = otext

  if (numbers) {
    let text_num = DOM.create(`div`, `button_text_number`)

    if (index <= 8) {
      text_num.textContent = `${index + 1}.`
    }
    else {
      let letter = App.LETTERS[index - 9]

      if (letter) {
        text_num.textContent = `${letter}.`
      }
    }

    text.append(text_num)
  }

  text.append(text_label)
  el.appendChild(text)

  if (args.title) {
    el.title = args.title
  }

  if (btn_cls) {
    for (let cls of btn_cls) {
      el.classList.add(cls)
    }
  }

  if (args.icon && App.show_menu_icons) {
    let sub = DOM.create(`div`, `aero_arrow menu_icon`)
    sub.textContent = args.icon
    el.appendChild(sub)
  }

  if (args.func) {
    DOM.ev(el, `click`, (e) => {
      if (args.close_all) {
        App.close_modals()
      }
      else if (args.close) {
        App[msg_name].close()
      }

      args.func()
    })
  }

  if (args.mfunc || args.func) {
    DOM.ev(el, `middle_click`, (e) => {
      if (args.close_all) {
        App.close_modals()
      }
      else if (args.mclose) {
        App[msg_name].close()
      }

      if (args.mfunc) {
        args.mfunc()
      }
      else if (args.func) {
        args.func()
      }
    })
  }

  DOM.ev(el, `contextmenu`, (e) => {
    if (args.close_all) {
      App.close_modals()
    }
    else if (args.close) {
      App[msg_name].close()
    }

    e.preventDefault()

    if (args.func) {
      args.func()
    }
  })
}

// Recompute shortcut labels (1-9, a-z) for currently visible menu buttons.
App.renumber_menu_buttons = (dialog) => {
  if (!dialog) {
    return
  }

  let buttons = DOM.els(`.aero_button`, dialog).filter(b => !b.closest(`.hidden`))
  let show_numbers = buttons.length <= 30

  for (let [index, btn] of buttons.entries()) {
    let text_num = DOM.el(`.button_text_number`, btn)

    if (!text_num) {
      continue
    }

    if (!show_numbers) {
      text_num.textContent = ``
      continue
    }

    if (index <= 8) {
      text_num.textContent = `${index + 1}.`
    }
    else {
      let letter = App.LETTERS[index - 9]
      text_num.textContent = letter ? `${letter}.` : ``
    }
  }
}

App.encode_uri = (uri) => {
  return encodeURIComponent(uri)
}

App.random_post = (user_id = 0) => {
  let url = new URL(`/random`, window.location.origin)

  if (user_id) {
    url.searchParams.set(`user_id`, user_id)
  }

  let path = url.pathname + url.search
  App.location(path)

  App.storage.cmd = {
    kind: `random`,
    value: path,
    date: Date.now(),
  }

  App.save_storage()
}

App.msg_show = (what, back_button = true, title = ``, tooltip = ``) => {
  let msg = App[`msg_${what}`]

  if (msg) {
    let back = DOM.el(`#${what}_opts_back`)

    if (back) {
      if (back_button) {
        DOM.show(back)
      }
      else {
        DOM.hide(back)
      }
    }

    if (title) {
      App.set_msg_title(msg, title, tooltip)
    }

    msg.show()
  }
}

App.modal_open = () => {
  return App.any_modal_open()
}

// Treat Settings and OTP modals as active when topmost so child prompts keep keyboard shortcuts.
App.settings_open = () => {
  if (!Msg.msg) {
    return false
  }

  let highest = Msg.msg.highest_instance()

  if (App.msg_settings && App.msg_settings.is_open() && (highest === App.msg_settings)) {
    return true
  }

  return Boolean(App.msg_otp && App.msg_otp.is_open() && (highest === App.msg_otp))
}

// Check whether the image modal is open and active (allowing the rotate corner popup above it).
App.modal_image_open = () => {
  if (!App.msg_image || !App.msg_image.is_open()) {
    return false
  }

  if (!Msg.msg) {
    return true
  }

  let highest = Msg.msg.highest_instance()
  return (highest === App.msg_image) || (highest === App.msg_corner)
}

App.input_focused = () => {
  let el = document.activeElement

  if (!el) {
    return false
  }

  let tag = el.tagName

  if ((tag === `INPUT`) || (tag === `TEXTAREA`) || (tag === `SELECT`)) {
    return true
  }

  return Boolean(el.isContentEditable)
}

App.open_tab = (url, target = `_blank`) => {
  window.open(url, target)
}

App.location = (where) => {
  window.location = where
}

App.goto_url = (url, new_tab = false) => {
  if (new_tab) {
    App.open_tab(url)
  }
  else {
    App.location(url)
  }
}

App.close_modals = () => {
  if (Msg.msg) {
    Msg.msg.close_all_higher()
  }
}

App.timeago = (date) => {
  let diff = Date.now() - date

  if (diff < App.MINUTE) {
    return [`just now`, 1]
  }

  // [unit size, singular, plural, upper bound]; level is the index + 2
  let units = [
    [App.MINUTE, `min`, `mins`, App.HOUR],
    [App.HOUR, `hr`, `hrs`, App.DAY],
    [App.DAY, `day`, `days`, App.MONTH],
    [App.MONTH, `month`, `months`, App.YEAR],
    [App.YEAR, `year`, `years`, App.DECADE],
    [App.DECADE, `decade`, `decades`, App.CENTURY],
    [App.CENTURY, `century`, `centuries`, App.MILLENNIUM],
    [App.MILLENNIUM, `millennium`, `millennia`, Infinity],
  ]

  for (let [index, [size, singular, plural, limit]] of units.entries()) {
    if (diff < limit) {
      let n = parseFloat((diff / size).toFixed(1))
      let word = n === 1 ? singular : plural
      return [`${n} ${word} ago`, index + 2]
    }
  }
}

App.login_feedback = () => {
  if (App.login_enabled && App.register_enabled) {
    App.pophtml(`You need to <a href="/login">login</a> or <a href="/register">register</a>`)
  }
  else if (App.login_enabled) {
    App.pophtml(`You need to <a href="/login">login</a>`)
  }
  else if (App.register_enabled) {
    App.pophtml(`You need to <a href="/register">register</a>`)
  }
  else {
    App.popmsg(`You are not logged in`)
  }
}

App.to_top = (smooth = false) => {
  window.scrollTo({
    top: 0,
    left: 0,
    behavior: smooth ? `smooth` : `auto`,
  })
}

App.to_bottom = (smooth = false) => {
  let height = Math.max(document.body.scrollHeight, document.documentElement.scrollHeight)

  window.scrollTo({
    top: height,
    left: 0,
    behavior: smooth ? `smooth` : `auto`,
  })
}

App.msgbox = (value, mode = `text`) => {
  if (!App.msg_info) {
    App.msg_info = Msg.factory({
      after_show: () => {
        App.current_msg = `msgbox`
      },
    })

    let t = DOM.el(`#template_msgbox`)
    App.msg_info.set(t.innerHTML)
  }

  let c = DOM.el(`#msgbox`)

  if (mode === `text`) {
    c.textContent = value
  }
  else if (mode === `html`) {
    c.innerHTML = ``
    c.append(value)
  }

  App.msg_info.show()
}

// Reuse a single flash modal so overlapping flashes can always be closed
// (a new persistent instance per call leaked DOM and orphaned the older one)
App.flash = (text) => {
  if (!App.msg_flash) {
    App.msg_flash = Msg.factory({
      close_on_overlay_click: false,
      window_x: `none`,
      class: `blue`,
      after_show: () => {
        App.current_msg = `flash`
      },
    })
  }

  App.msg_flash.show(text)
}

App.close_flash = () => {
  if (App.msg_flash) {
    App.msg_flash.close()
  }
}

App.icon = (what) => {
  return App.icons[what]
}

App.media_icon = (what) => {
  return App.media_icons[what]
}

App.auxclick = (el) => {
  let event = new MouseEvent(`auxclick`, {
    bubbles: true,
    cancelable: true,
    button: 1,
  })

  el.dispatchEvent(event)
}

App.no_mod = (e) => {
  return !e.ctrlKey && !e.shiftKey
}

App.double_confirm = (message, func, confirmed = false) => {
  let yes

  if (confirmed) {
    yes = `Yes!`
  }
  else {
    yes = `Yes`
  }

  let confirm_args = {
    yes,
    message,
    callback_yes: () => {
      if (confirmed) {
        func()
      }
      else {
        App.double_confirm(message, func, true)
      }
    },
  }

  App.confirmbox(confirm_args)
}

App.get_youtube_id = (url) => {
  let v_id = false
  let list_id = false
  let split = url.split(/(vi\/|v%3D|v=|\/v\/|youtu\.be\/|\/embed\/|\/live\/)/)
  let id = undefined !== split[2] ? split[2].split(/[^0-9a-z_-]/i)[0] : split[0]
  v_id = id.length === 11 ? id : false
  let list_match = url.match(/(?:\?|&)(list=[0-9A-Za-z_-]+)/)
  let index_match = url.match(/(?:\?|&)(index=[0-9]+)/)

  if (list_match) {
    list_id = list_match[1].replace(`list=`, ``)
  }

  if (list_id && !v_id) {
    let index = 0

    if (index_match) {
      index = parseInt(index_match[1].replace(`index=`, ``)) - 1
    }

    return [`list`, [list_id, index]]
  }
  else if (v_id) {
    return [`video`, v_id]
  }
}

App.is_a_url = (s) => {
  if (s.includes(` `)) {
    return false
  }

  if (s.startsWith(`http://`) || s.startsWith(`https://`)) {
    if (s.length <= (s.indexOf(`://`) + 3)) {
      return false
    }

    if (s.endsWith(`]`)) {
      return false
    }
    else if (s.endsWith(`"`)) {
      return false
    }
    else if (s.endsWith(`'`)) {
      return false
    }

    return true
  }

  return false
}

App.urlize = (text) => {
  let re = /(\bhttps?:\/\/[^\s"'<>]+)/gi

  return text.replace(re, (match) => {
    let href = App.safe_url(match)

    if (!href) {
      return match
    }

    let safe_href = href.replace(/"/g, `&quot;`)
    return `<a href="${safe_href}">${App.safe_html(match)}</a>`
  })
}

App.untab_string = (s) => {
  s = s.replace(/\t/gm, `  `)
  let lines = s.split(`\n`)

  if (lines.length <= 1) {
    return s
  }

  // Remove the common leading indentation (only when every non-blank line is indented)
  let pos = -1

  for (let line of lines) {
    if (!line.trim()) {
      continue
    }

    let m = line.match(/^\s+/)

    if (!m) {
      return s
    }

    if ((pos === -1) || (m[0].length < pos)) {
      pos = m[0].length
    }
  }

  if (pos <= 0) {
    return s
  }

  let spaces = ` `.repeat(pos)
  return lines.map(line => line.startsWith(spaces) ? line.slice(pos) : line).join(`\n`)
}

App.is_ascii_art = (text) => {
  // If text is very short, it's unlikely to be ASCII art
  if (!text || (text.length < 20)) {
    return false
  }

  // If it contains URLs returl false
  let url_regex = /https?:\/\/[^\s]+/gi

  if (url_regex.test(text)) {
    return false
  }

  let lines = text.split(`\n`)

  // ASCII art usually has multiple lines
  if (lines.length < 3) {
    return false
  }

  // Check line length consistency
  let line_lengths = lines.map(line => line.length)
  let avg_line_length = line_lengths.reduce((a, b) => a + b, 0) / line_lengths.length
  let line_dev = line_lengths.map(len => Math.abs(len - avg_line_length))
  let avg_dev = line_dev.reduce((a, b) => a + b, 0) / line_dev.length

  // Character distribution analysis
  let total_chars = text.length
  let alpha_chars = (text.match(/[a-zA-Z]/g) || []).length

  // Keep "-" last so it is literal (inside "#-_" it was a range that matched digits and capitals)
  let special_chars = (text.match(/[/\\|(){}[\]<>*#_+=^~`-]/g) || []).length

  // Calculate key ratios
  let alpha_ratio = alpha_chars / total_chars
  let special_ratio = special_chars / total_chars
  let line_consistency = 1 - (avg_dev / avg_line_length)

  // Scoring system
  let score = 0

  // High special character ratio indicates ASCII art
  if (special_ratio > 0.15) {
    score += 2
  }

  // Low alphabetic character ratio indicates ASCII art
  if (alpha_ratio < 0.4) {
    score += 2
  }

  // Consistent line lengths indicate ASCII art
  if (line_consistency > 0.8) {
    score += 2
  }

  // ASCII art usually has longer lines
  if (avg_line_length > 30) {
    score += 1
  }

  // Multiple lines are common in ASCII art
  if (lines.length > 5) {
    score += 1
  }

  // Threshold can be adjusted based on testing
  return score >= 4
}

// Format a byte count with decimal units (1 mb = 1,000,000 bytes), matching the server's sizes and limits
App.size_string = (bytes) => {
  if (bytes < 1000) {
    return `${bytes} b`
  }

  let units = [`kb`, `mb`, `gb`, `tb`]
  let value = bytes

  for (let unit of units) {
    value /= 1000

    if ((value < 1000) || (unit === `tb`)) {
      return `${value.toFixed(1)} ${unit}`
    }
  }
}

App.feedback = async (response) => {
  let json = await App.json(response)

  if (json && json.message) {
    App.popmsg(json.message)
  }
  else if (response.statusText) {
    App.popmsg(response.statusText)
  }
}

App.json = async (response) => {
  return await response.json().catch(() => ({}))
}

// POST a JSON body and return the Response, or null on a network error (already reported).
// An optional flash message is shown during the request and always closed afterwards,
// so a dropped connection can't leave the blocking flash modal stuck on screen.
App.post_json = async (url, data = {}, flash = ``) => {
  if (flash) {
    App.flash(flash)
  }

  try {
    return await App.fetch(url, {
      method: `POST`,
      headers: {
        "Content-Type": `application/json`,
      },
      body: JSON.stringify(data),
    })
  }
  catch (err) {
    App.print_error(err)
    App.popmsg(`Network error, please try again`)
    return null
  }
  finally {
    if (flash) {
      App.close_flash()
    }
  }
}

App.num_lines = (text) => {
  return text.split(`\n`).length
}

App.is_filename = (str) => {
  str = str.toLowerCase().trim()

  if (!str) {
    return false
  }

  // Contains
  if (!/^[a-z0-9_.-]+$/.test(str)) {
    return false
  }

  // Starts with
  if (!/^[a-z0-9]/.test(str)) {
    return false
  }

  // Ends with
  if (!/[a-z0-9]$/.test(str)) {
    return false
  }

  // Check that it contains at least 1 dot
  if (str.indexOf(`.`) < 1) {
    return false
  }

  // Check if it contains dots in succession
  if (str.includes(`..`)) {
    return false
  }

  return true
}

App.reload = () => {
  window.location.reload()
}

App.change_menu_icon = (what, value) => {
  let menu_item = DOM.el(`#${what}`)
  let icon = DOM.el(`.menu_icon`, menu_item)
  icon.textContent = value
}

App.random_action = (what, new_tab = false, user_id = 0) => {
  if (App.random_mode === `page`) {
    what = what === `random` ? `` : what
    App.do_random_page(what, new_tab)
    return
  }

  let base_path = what === `any` ? `/random` : `/random/${what}`
  let url = new URL(base_path, window.location.origin)

  if (user_id) {
    url.searchParams.set(`user_id`, user_id)
  }

  let path = url.pathname + url.search

  App.storage.cmd = {
    kind: `random`,
    value: path,
    date: Date.now(),
  }

  App.save_storage()

  if (new_tab) {
    App.open_tab(path)
  }
  else {
    App.location(path)
  }
}

App.next_action = (what, new_tab = false, user_id = 0) => {
  let post_id

  if (App.post) {
    post_id = App.post.id
  }

  let next_base = what === `any` ? `/next` : `/next/${what}`
  let next_url = new URL(next_base, window.location.origin)

  if (user_id) {
    next_url.searchParams.set(`user_id`, user_id)
  }

  let target_path

  if (!post_id) {
    let fresh_base = what === `any` ? `/fresh` : `/fresh/${what}`
    let fresh_url = new URL(fresh_base, window.location.origin)

    if (user_id) {
      fresh_url.searchParams.set(`user_id`, user_id)
    }

    target_path = fresh_url.pathname + fresh_url.search
  }
  else {
    next_url.searchParams.set(`post_id`, post_id)
    target_path = next_url.pathname + next_url.search
  }

  // Always save the /next path so the corner pill steps forward even after starting via /fresh.
  App.storage.cmd = {
    kind: `next`,
    value: next_url.pathname + next_url.search,
    date: Date.now(),
  }

  App.save_storage()
  App.goto_url(target_path, new_tab)
}

App.explore_overview_status = (text) => {
  let container = DOM.el(`#explore_overview`)

  if (!container) {
    return
  }

  container.innerHTML = ``
  let status = DOM.create(`div`, `explore_overview_status`)
  status.textContent = text
  container.appendChild(status)
}

// Check whether the Explore modal is currently open and topmost.
App.explore_open = () => {
  if (!Msg.msg || !App.msg_explore || !App.msg_explore.is_open()) {
    return false
  }

  return Msg.msg.highest_instance() === App.msg_explore
}

// Return the currently rendered Explore overview item elements.
App.explore_overview_items = () => {
  let container = DOM.el(`#explore_overview`)

  if (!container) {
    return []
  }

  return DOM.els(`.explore_overview_item`, container)
}

// Check whether the Explore overview panel is open and showing content.
App.explore_overview_visible = () => {
  if (!App.explore_open() || !App.show_overview) {
    return false
  }

  let container = DOM.el(`#explore_overview`)
  return Boolean(container && container.children.length)
}

// Mark one Explore overview item as selected, clearing any previous selection.
App.select_explore_overview_item = (item, scroll = false) => {
  if (!item) {
    return
  }

  let items = App.explore_overview_items()

  for (let el of items) {
    el.classList.toggle(`selected`, el === item)
  }

  if (scroll) {
    item.scrollIntoView({block: `nearest`})
  }
}

// Return the selected Explore overview item, falling back to the first item if none is selected.
App.get_selected_explore_overview = () => {
  let items = App.explore_overview_items()

  if (!items.length) {
    return null
  }

  let selected = items.find(el => el.classList.contains(`selected`))

  if (!selected) {
    selected = items[0]
    App.select_explore_overview_item(selected)
  }

  return selected
}

// Return the active CSS grid column count for the Explore overview container.
App.explore_overview_columns = (container) => {
  if (container && window.getComputedStyle) {
    let template = window.getComputedStyle(container).gridTemplateColumns

    if (template && (template !== `none`)) {
      let cols = template.trim().split(/\s+/).length

      if (cols >= 1) {
        return cols
      }
    }
  }

  return 2
}

// Move the Explore overview selection across the grid with arrow keys, wrapping within the active row or column.
App.move_explore_overview = (direction) => {
  let items = App.explore_overview_items()

  if (!items.length) {
    return false
  }

  let selected = App.get_selected_explore_overview()
  let idx = items.indexOf(selected)
  let container = DOM.el(`#explore_overview`)
  let cols = App.explore_overview_columns(container)
  let row = Math.floor(idx / cols)
  let col = idx % cols
  let next_idx = idx

  if ((direction === `ArrowLeft`) || (direction === `ArrowRight`)) {
    let row_start = row * cols
    let row_end = Math.min(items.length - 1, row_start + cols - 1)
    let row_len = row_end - row_start + 1
    let step = direction === `ArrowRight` ? 1 : -1
    next_idx = row_start + ((col + step + row_len) % row_len)
  }
  else if ((direction === `ArrowUp`) || (direction === `ArrowDown`)) {
    let last_row = Math.floor((items.length - 1 - col) / cols)
    let col_len = last_row + 1
    let step = direction === `ArrowDown` ? 1 : -1
    let next_row = (row + step + col_len) % col_len
    next_idx = (next_row * cols) + col
  }

  App.select_explore_overview_item(items[next_idx], true)
  return true
}

// Re-roll the Explore overview for the currently active media type.
App.reroll_explore_overview = () => {
  if (!App.explore_open() || !App.show_overview) {
    return false
  }

  let media_type = App.overview_media_type || ``
  App.load_explore_overview(media_type, App.explore_user_id, true)
  return true
}

App.render_explore_overview = (items = []) => {
  let container = DOM.el(`#explore_overview`)

  if (!container) {
    return
  }

  container.innerHTML = ``
  App.overview_mouse_x = null
  App.overview_mouse_y = null

  if (!items.length) {
    App.explore_overview_status(`No results`)
    return
  }

  for (let item of items) {
    if (!item || !item.name || !item.sample) {
      continue
    }

    let card = DOM.create(`div`, `explore_overview_item`)
    card.dataset.post = item.name
    card.title = item.title || item.name
    let thumb = DOM.create(`div`, `explore_overview_thumb`)
    thumb.style.backgroundImage = `url(${item.sample}), url(/static/img/cover.jpg)`
    let title = DOM.create(`div`, `explore_overview_title`)
    title.textContent = item.title || item.name
    card.appendChild(thumb)
    card.appendChild(title)
    container.appendChild(card)

    DOM.ev(card, `click`, () => {
      App.close_modals()
      App.location(item.url || `/post/${item.name}`)
    })

    DOM.ev(card, `middle_click`, (e) => {
      App.select_explore_overview_item(card)
      App.open_tab(item.url || `/post/${item.name}`)
    })
  }

  let first = DOM.el(`.explore_overview_item`, container)

  if (first) {
    App.select_explore_overview_item(first)
  }
  else {
    App.explore_overview_status(`No results`)
  }
}

App.clear_explore_overview = () => {
  App.overview_req_id = (App.overview_req_id || 0) + 1
  App.overview_loaded_key = ``
  App.overview_media_type = ``
  App.overview_user_id = undefined
  App.set_explore_highlight()
  let container = DOM.el(`#explore_overview`)

  if (container) {
    container.innerHTML = ``
  }
}

App.scroll_explore_overview = () => {
  if (!App.is_mobile()) {
    return
  }

  let msg = App.msg_explore

  if (!msg || !msg.is_open() || !msg.content_container) {
    return
  }

  let container = DOM.el(`#explore_overview`)

  if (!container || !container.children.length) {
    return
  }

  window.requestAnimationFrame(() => {
    if (!msg.is_open() || !container.children.length) {
      return
    }

    let scroller = msg.content_container
    let scroller_rect = scroller.getBoundingClientRect()
    let overview_rect = container.getBoundingClientRect()
    let overview_top = scroller.scrollTop + overview_rect.top - scroller_rect.top
    let max_scroll = Math.max(0, scroller.scrollHeight - scroller.clientHeight)
    let target = Math.min(max_scroll, Math.max(0, overview_top))

    scroller.scrollTo({
      top: target,
      behavior: `smooth`,
    })
  })
}

// Check whether a media type is valid for Explore overview rolling.
App.is_explore_roll_type = (media_type) => {
  return (media_type === `any`) || App.media_types.includes(media_type)
}

// Return the last rolled Explore type from storage, falling back to images.
App.get_explore_roll_type = () => {
  App.get_storage()
  let saved = App.storage_value(`explore_roll_type`, ``)

  if (App.is_explore_roll_type(saved)) {
    return saved
  }

  return `image`
}

// Persist the last rolled Explore type in localStorage.
App.save_explore_roll_type = (media_type) => {
  if (!App.is_explore_roll_type(media_type)) {
    return
  }

  App.get_storage()
  App.storage.explore_roll_type = media_type
  App.save_storage()
}

// Underline the Explore type button matching the active overview roll type.
App.set_explore_highlight = (media_type = ``) => {
  App.button_highlight(`explore_opts_any`, media_type === `any`)

  for (let m_type of App.media_types) {
    App.button_highlight(`explore_opts_${m_type}`, media_type === m_type)
  }
}

App.load_explore_overview = async (media_type, user_id = App.explore_user_id, force = false, scroll = false) => {
  if (!App.show_overview) {
    return
  }

  if (media_type) {
    App.save_explore_roll_type(media_type)
  }
  else if (App.post && App.is_explore_roll_type(App.post.media_type)) {
    media_type = App.post.media_type
  }
  else {
    media_type = App.get_explore_roll_type()
  }

  let container = DOM.el(`#explore_overview`)

  if (!container) {
    return
  }

  App.overview_media_type = media_type
  App.set_explore_highlight(media_type)
  let target_user_id = user_id || 0
  let cache_key = `${media_type}:${target_user_id}`

  if (!force && (App.overview_loaded_key === cache_key) && container.children.length) {
    App.get_selected_explore_overview()

    if (scroll) {
      App.scroll_explore_overview()
    }

    return
  }

  App.overview_req_id = (App.overview_req_id || 0) + 1
  let req_id = App.overview_req_id
  App.overview_user_id = target_user_id
  App.explore_overview_status(`Loading`)

  try {
    let url = new URL(`/get_overview`, window.location.origin)
    url.searchParams.set(`media_type`, media_type)

    if (target_user_id) {
      url.searchParams.set(`user_id`, target_user_id)
    }

    let response = await App.fetch(url.pathname + url.search)
    let json = await App.json(response)

    if (req_id !== App.overview_req_id) {
      return
    }

    if (!response.ok) {
      App.overview_loaded_key = ``
      App.explore_overview_status(`No results`)

      if (scroll) {
        App.scroll_explore_overview()
      }

      return
    }

    App.overview_loaded_key = cache_key
    App.render_explore_overview(json.items || [])

    if (scroll) {
      App.scroll_explore_overview()
    }
  }
  catch (error) {
    if (req_id !== App.overview_req_id) {
      return
    }

    App.overview_loaded_key = ``
    App.explore_overview_status(`No results`)

    if (scroll) {
      App.scroll_explore_overview()
    }
  }
}

App.show_explore = (what = `menu`, back_button = false, user_id = 0, parent = `menu`, user_name = ``) => {
  App.random_mode = what
  App.explore_user_id = user_id || 0
  let title = `Explore`
  let title_tooltip = ``

  if (App.explore_user_id) {
    let [short_name, full_name] = App.format_user_menu_name(user_name || App.user_name)
    title = `Explore: ${short_name}`

    if (short_name !== full_name) {
      title_tooltip = `Explore: ${full_name}`
    }
  }

  App.setup_random_opts(false, parent, `explore`, title, title_tooltip)

  if (App.msg_explore) {
    App.msg_explore.hb_parent = parent
  }

  // Blur focused elements (such as the video player or form inputs) so Explore shortcuts work.
  if (document.activeElement && (document.activeElement !== document.body)) {
    document.activeElement.blur()
  }

  App.overview_mouse_x = null
  App.overview_mouse_y = null
  App.msg_show(`explore`, back_button, title, title_tooltip)

  if (App.is_mobile()) {
    if ((App.overview_user_id !== undefined) && (App.overview_user_id !== App.explore_user_id)) {
      App.clear_explore_overview()
    }

    return
  }

  App.load_explore_overview(``, App.explore_user_id, false)
}

App.show_random = (what = `menu`, back_button = false) => {
  App.random_mode = what
  App.setup_random_opts(false, `menu`, `random`, `Random`)
  App.msg_show(`random`, back_button, `Random`)
}

App.any_modal_open = (what = `all`) => {
  if (!Msg.msg) {
    return false
  }

  if (what === `all`) {
    return Msg.msg.any_open()
  }
  else if (what === `higher`) {
    return Msg.msg.any_higher_open()
  }
  else if (what === `lower`) {
    return Msg.msg.any_lower_open()
  }
}

App.is_mobile = () => {
  return Boolean(window.matchMedia && window.matchMedia(`(max-width: 768px)`).matches)
}

App.is_touch = () => {
  return Boolean(window.matchMedia && window.matchMedia(`(hover: none) and (pointer: coarse)`).matches)
}

App.viewport_height = () => {
  return Math.max(document.documentElement.clientHeight || 0, window.innerHeight || 0)
}

App.prompt_search = (what) => {
  let where

  if (App.is_admin) {
    where = `admin`
  }
  else {
    where = `list`
  }

  function get_path(query) {
    return `/${where}/${what}?query=${encodeURIComponent(query)}`
  }

  let prompt_args = {
    placeholder: `Enter search term`,
    max: 250,
    callback: (query) => {
      let path = get_path(query)
      App.goto_url(path)
    },
    alt_callback: (query) => {
      let path = get_path(query)
      App.open_tab(path)
    },
  }

  App.prompt_text(prompt_args)
}

App.is_disabled = (el) => {
  return el.classList.contains(`strike`) || el.disabled
}

App.corner_msg = (args = {}) => {
  let clickable = Boolean(args.on_click)

  let def_args = {
    mode: `normal`,
    delay: 5000,
    on_click: () => {},
    on_middle_click: () => {},
  }

  App.fill_def_args(def_args, args)

  if (App.msg_corner) {
    App.msg_corner.close()
    App.msg_corner = null
  }

  App.msg_corner = Msg.factory({
    id: `corner_msg`,
    preset: `popup_autoclose`,
    position: `bottomright`,
    autoclose_delay: args.delay,
    on_click: () => {
      args.on_click()
    },
    on_middle_click: () => {
      args.on_middle_click()
    },
    after_show: () => {
      App.current_msg = `corner`
    },
    zStack_level: 52000000,
  })

  App.corner_mode = args.mode
  App.msg_corner.show(args.content !== undefined ? args.content : args.text)

  if (App.msg_corner.window) {
    App.msg_corner.window.classList.toggle(`corner_msg_clickable`, clickable)
  }
}

App.close_corner_msg = () => {
  if (App.msg_corner) {
    App.msg_corner.close()
  }
}

App.check_cmd = () => {
  if (!App.storage.cmd) {
    return false
  }

  if ((App.storage.cmd.kind === `next`) && !App.post) {
    return false
  }

  let now = Date.now()

  if ((now - App.storage.cmd.date) > (App.SECOND * 10)) {
    return false
  }

  App.corner_msg({
    text: `Click to do this again`,
    delay: App.corner_msg_delay,
    on_click: () => {
      App.run_cmd()
    },
  })
}

App.run_cmd = () => {
  let path

  if (App.storage.cmd.kind === `next`) {
    if (!App.post) {
      return
    }

    let post_id = App.post.id

    if (!post_id) {
      return
    }

    let base_path = App.storage.cmd.value
    let url = new URL(base_path, window.location.origin)
    url.searchParams.set(`post_id`, post_id)
    path = url.pathname + url.search
  }
  else {
    path = App.storage.cmd.value
  }

  App.storage.cmd.date = Date.now()
  App.save_storage()
  App.location(path)
}

App.clamp = (value, max, min) => {
  if (value > max) {
    return max
  }
  else if (value < min) {
    return min
  }

  return value
}

App.cleanlist = (cls) => {
  return cls.match(/\S+/g) || []
}

App.button_highlight = (what, add = true) => {
  let item = DOM.el(`#${what}`)

  if (item) {
    if (add) {
      item.classList.add(`button_highlight`)
    }
    else {
      item.classList.remove(`button_highlight`)
    }
  }
}

App.blink = (el) => {
  el.classList.add(`blink`)

  setTimeout(() => {
    el.classList.remove(`blink`)
  }, 1000)
}

App.is_post = () => {
  return App.mode === `post`
}

App.image_embed = () => {
  return App.is_post() && App.post.image_embed
}

App.multimedia_embed = () => {
  return App.is_post() && (App.post.video_embed || App.post.audio_embed)
}

App.start_double_tap = () => {
  let ctrl_tap_count = 0
  let shift_tap_count = 0

  let ctrl_reset_debouncer = App.create_debouncer(() => {
    ctrl_tap_count = 0
  }, App.double_tap_delay)

  let shift_reset_debouncer = App.create_debouncer(() => {
    shift_tap_count = 0
  }, App.double_tap_delay)

  DOM.ev(document, `keydown`, (e) => {
    if (e.key === `Control`) {
      ctrl_tap_count += 1
      ctrl_reset_debouncer.call()

      if (ctrl_tap_count === 2) {
        ctrl_tap_count = 0
        ctrl_reset_debouncer.cancel()
        App.handle_double_ctrl()
      }
    }
    else if (e.key === `Shift`) {
      shift_tap_count += 1
      shift_reset_debouncer.call()

      if (shift_tap_count === 2) {
        shift_tap_count = 0
        shift_reset_debouncer.cancel()
        App.handle_double_shift()
      }
    }
  })
}

App.handle_double_ctrl = () => {
  if (App.is_post()) {
    if ([`flash`].includes(App.post.media_type)) {
      return
    }

    App.toggle_max()
  }
}

App.handle_double_shift = () => {
  if (App.is_post()) {
    if ([`flash`].includes(App.post.media_type)) {
      return
    }
  }

  App.toggle_main_menu()
}

App.show_main_menu = () => {
  App.setup_menu_opts(true)
}

App.toggle_main_menu = () => {
  if (!App.msg_menu || !App.menu_has_items) {
    return
  }

  // Blur focused elements (such as the video player) so modal shortcuts work
  if (document.activeElement && (document.activeElement !== document.body)) {
    document.activeElement.blur()
  }

  App.msg_menu.toggle()
}

App.random_int = (args = {}) => {
  let def_args = {
    exclude: [],
  }

  App.fill_def_args(def_args, args)

  if (args.exclude.length > 0) {
    let available = []

    for (let i = args.min; i <= args.max; i++) {
      if (!args.exclude.includes(i)) {
        available.push(i)
      }
    }

    if (available.length === 0) {
      return
    }

    let random_index

    if (args.rand) {
      random_index = Math.floor(args.rand() * available.length)
    }
    else {
      random_index = Math.floor(Math.random() * available.length)
    }

    return available[random_index]
  }

  if (args.rand) {
    return Math.floor(args.rand() * (args.max - args.min + 1) + args.min)
  }

  return Math.floor(Math.random() * (args.max - args.min + 1) + args.min)
}

App.text_selected = () => {
  let selection = window.getSelection()
  return selection && (selection.toString().length > 0)
}

App.setup_overview = () => {
  if (App.overview_done || !App.show_overview) {
    return
  }

  for (let btn of DOM.els(`.roll_button`, `#explore_main`)) {
    let media_type = btn.id.split(`_`).at(-1)
    let what

    if (media_type === `any`) {
      what = `posts`
    }
    else {
      what = `${media_type} posts`
    }

    btn.title = `Roll random ${what}`

    DOM.ev(btn, `click`, () => {
      App.load_explore_overview(media_type, App.explore_user_id, true, true)
    })
  }

  let main = DOM.el(`#explore_main`)

  // Track real pointer movement so hovering changes the selected card while ignoring synthetic events on render.
  if (main) {
    DOM.ev(main, `mousemove`, (e) => {
      let moved = Boolean(e.movementX || e.movementY)

      if (typeof App.overview_mouse_x === `number`) {
        moved = moved || (e.clientX !== App.overview_mouse_x) || (e.clientY !== App.overview_mouse_y)
      }

      App.overview_mouse_x = e.clientX
      App.overview_mouse_y = e.clientY

      if (!moved) {
        return
      }

      let card = e.target.closest(`.explore_overview_item`)

      if (card) {
        App.select_explore_overview_item(card)
      }
    })
  }

  App.overview_done = true
}

App.clean_string = (text, n = 0, mode = `single`, strip_mode = `both`) => {
  if (mode === `single`) {
    text = text.replace(/\s+/g, ` `)
  }
  else {
    text = text.replace(/\r\n?/g, `\n`)
    text = text.replace(/[^\S\n]+/g, ` `)
    text = text.replace(/ ?\n ?/g, `\n`)
    text = text.replace(/\n{3,}/g, `\n\n`)
  }

  if ((strip_mode === `both`) || (strip_mode === `left`)) {
    text = text.trimStart()
  }

  if (n > 0) {
    text = Array.from(text).slice(0, n).join(``)
  }

  if ((strip_mode === `both`) || (strip_mode === `right`)) {
    text = text.trimEnd()
  }

  return text
}