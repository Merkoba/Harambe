// Read and clear the one-shot flag set when finishing the first-time welcome screen.
App.consume_welcome_settings_flag = () => {
  if (App.storage && App.storage.open_settings_after_welcome) {
    delete App.storage.open_settings_after_welcome
    App.save_storage()
    return true
  }

  return false
}

App.init = () => {
  App.is_upload = true
  App.clicked = false
  App.make_file_declined = false
  let open_settings = Boolean(App.is_user && App.consume_welcome_settings_flag())

  window.addEventListener(`pageshow`, (e) => {
    if (e.persisted || !open_settings) {
      App.close_modals()
    }

    App.clicked = false
    App.make_file_declined = false
    App.magic_choice = null
    App.clear_magic_checkboxes()
    App.update_magic_indicator()

    if (e.persisted && App.captcha) {
      App.captcha.reset()
    }
  })

  App.setup_dragdrop()
  App.setup_image()
  App.setup_video()
  App.setup_menu()
  App.setup_non_user()
  App.setup_upload_captcha()
  App.setup_submit()
  App.setup_actions()
  App.setup_zip()
  App.setup_pickers()
  App.setup_keys()
  App.setup_pastebin()
  App.setup_description()

  if (open_settings) {
    App.show_settings()
  }
  else {
    App.focus_title()
  }
}

App.setup_upload_captcha = () => {
  let form = DOM.el(`#form`)
  let submit_btn = DOM.el(`#submit_btn`)

  App.captcha = App.setup_captcha({
    container: DOM.el(`#captcha_box`),
    form,
    submit_btn,
    on_error: (text, focus_el = null) => {
      if (focus_el) {
        focus_el.classList.add(`input_invalid`)
      }

      App.popmsg(text, () => {
        if (focus_el) {
          focus_el.focus()
        }
      })
    },
    on_submit: () => {
      App.apply_magic_choice()
      App.clicked = true
      App.uploading()
      form.submit()
    },
  })
}

App.validate = (args = {}) => {
  let def_args = {
    make_file: true,
    check_magic: false,
  }

  App.fill_def_args(def_args, args)

  if (App.clicked) {
    App.print_info(`Validate: Clicked`)
    return false
  }

  let title = App.get_title()
  let description = App.get_description()

  if (args.make_file && !App.make_file_declined) {
    if (description && App.is_filename(title)) {
      App.ask_make_file()
      return false
    }
  }

  let title_is_url = false

  if (title) {
    if (title.length > App.max_title_length) {
      App.popmsg(`Title is too long`)
      return false
    }

    title_is_url = App.is_a_url(title)

    if (!title_is_url) {
      if (App.contains_url(title)) {
        App.popmsg(`Title cannot contain a url`)
        return false
      }
    }
  }

  if (description) {
    if (description.length > App.max_description_length) {
      App.popmsg(`Description is too long`)
      return false
    }
  }

  let texts = App.get_texts()

  if (App.num_active_files() === 0) {
    if (!title_is_url && !description.trim() && !texts.length) {
      App.file_trigger()
      return false
    }
  }

  if (!App.check_total_size()) {
    App.popmsg(`Total size is too big`)
    return false
  }

  if (texts.length) {
    for (let text of texts) {
      if (text.length > App.max_pastebin_length) {
        App.popmsg(`Text is too long`)
        return false
      }
    }
  }

  if (App.is_mage && args.check_magic) {
    if (!App.check_magic()) {
      return false
    }
  }

  if (App.captcha) {
    if (App.captcha.is_loading()) {
      return false
    }

    if (App.captcha.is_required() && !App.captcha.is_loaded()) {
      App.captcha.request_for_submit()
      return false
    }

    if (!App.captcha.validate()) {
      return false
    }
  }

  App.apply_magic_choice()
  App.clicked = true

  if (App.captcha) {
    let submit_btn = DOM.el(`#submit_btn`)
    App.captcha.set_submit_busy(submit_btn ? submit_btn.dataset.busy : ``)
  }

  App.uploading()
  return true
}

App.submit_form = (check = true, args = {}) => {
  if (check && !App.validate(args)) {
    return
  }

  if (!check) {
    App.uploading()
  }

  DOM.el(`#form`).submit()
}

App.reflect_file = (file) => {
  if (!file) {
    file = App.get_last_used_picker(true)
  }

  if (!App.check_total_size()) {
    App.reset_file(file)
    App.popmsg(`That file is too big`)
    return false
  }

  App.check_file_media(file)
  return true
}

App.revoke_media_url = () => {
  if (App.media_object_url) {
    URL.revokeObjectURL(App.media_object_url)
    App.media_object_url = null
  }
}

App.reset_file = (file) => {
  if (file) {
    file.value = null
  }

  App.revoke_media_url()
  App.reset_image()
  App.reset_video()
  let image = DOM.el(`#image`)

  if (image) {
    DOM.show(image)
  }

  App.on_picker_change()
}

App.pick_banner = () => {
  if (!Array.isArray(App.banners) || !App.banners.length) {
    return ``
  }

  let idx = Math.floor(Math.random() * App.banners.length)
  return App.banners[idx]
}

App.reset_image = () => {
  let image = DOM.el(`#image`)

  if (!image) {
    return
  }

  if (!App.banner) {
    App.banner = App.pick_banner()
  }

  if (App.banner) {
    let target = App.banner.startsWith(`/`) ? App.banner : `/static/img/${App.banner}`

    // Only banners get the theme tint, never previews of picked files
    image.classList.add(`banner`)

    if (image.getAttribute(`src`) !== target) {
      image.src = target
    }
  }
}

App.reset_video = () => {
  let video = DOM.el(`#video`)

  if (!video) {
    return
  }

  video.pause()
  video.removeAttribute(`src`)
  DOM.hide(video)
}

App.num_pickers = () => {
  return DOM.els(`.picker`).length
}

App.add_picker = (show = false) => {
  if (App.check_max_files()) {
    return
  }

  let num_pickers = App.num_pickers()

  if (show && (num_pickers > 0)) {
    let empty = App.get_empty_picker()

    if (empty.files.length === 0) {
      empty.click()
      return empty
    }
  }

  let t = DOM.el(`#template_picker`)
  let el = DOM.create(`div`, `picker`)
  el.innerHTML = t.innerHTML
  let input = DOM.el(`input`, el)
  input.id = `file_${num_pickers}`
  input.name = `file`
  let file = DOM.el(`.picker_file`, el)
  App.add_drag_events(el)

  DOM.ev(input, `change`, (e) => {
    App.clicked = false
    App.remove_duplicate_files()
    App.check_multi_files(input)
    App.on_picker_change()
    App.file_title(file)
  })

  DOM.ev(el, `click`, (e) => {
    if (e.shiftKey || e.ctrlKey || e.altKey) {
      e.preventDefault()
      App.reset_file(input)
    }
  })

  DOM.ev(el, `middle_click`, (e) => {
    e.preventDefault()
    App.remove_picker(el)
  })

  let clear = DOM.el(`.picker_clear`, el)

  DOM.ev(clear, `click`, (e) => {
    App.reset_file(input)
  })

  let title = DOM.el(`.picker_title`, el)

  DOM.ev(title, `click`, (e) => {
    if (input.files.length > 0) {
      App.set_title(App.get_file_title(input.files[0]))
    }
  })

  let view = DOM.el(`.picker_view`, el)

  DOM.ev(view, `click`, (e) => {
    if (input.files.length > 0) {
      App.check_file_media(input)
    }
  })

  let remove = DOM.el(`.picker_remove`, el)

  if (remove) {
    DOM.ev(remove, `click`, (e) => {
      App.remove_picker(el)
    })
  }

  let c = DOM.el(`#pickers`)
  c.appendChild(el)
  App.on_picker_change()

  if (show) {
    input.click()
  }

  return file
}

App.file_trigger = () => {
  let file = App.get_empty_picker()

  if (file) {
    file.click()
  }
}

App.is_empty_input = (input) => {
  return input.files.length === 0
}

App.get_empty_picker = (fallback = true) => {
  let files = DOM.els(`.picker_file`)
  files = files.slice(0).reverse()
  let empty = []

  for (let file of files) {
    if (App.is_empty_input(file)) {
      empty.push(file)
    }
  }

  if (empty.length) {
    return empty.at(-1)
  }

  if (fallback) {
    return files[0]
  }
}

App.remove_picker = (picker, reflect = true) => {
  let pickers = DOM.els(`.picker`)

  if (!pickers.length) {
    return
  }

  if (pickers.length === 1) {
    let file = DOM.el(`input`, pickers[0])
    App.reset_file(file)
    return
  }

  if (!picker) {
    picker = App.get_last_used_picker()
  }

  if (!picker) {
    return
  }

  picker.remove()

  if (reflect) {
    App.reflect_file()
  }

  let empty = App.get_empty_picker(false)

  if (!empty) {
    App.add_picker()
  }

  App.on_picker_change()
}

App.on_picker_change = () => {
  App.check_files_used()
  App.update_size()
  App.update_magic_indicator()
}

App.reset_file_media = (picker) => {
  let file = DOM.el(`input`, picker)

  if (App.media_picker === file) {
    App.reset_file(file)
  }
}

App.num_active_files = () => {
  return App.get_active_files().length
}

App.get_active_files = () => {
  let files = DOM.els(`.picker_file`)
  let active = []

  for (let file of files) {
    let file_length = file.files.length

    if (file_length === 0) {
      continue
    }

    if (file_length > 1) {
      continue
    }

    if (file.files[0].size > App.max_size) {
      continue
    }

    if (!file.files[0].name) {
      continue
    }

    active.push(file)
  }

  return active
}

App.remove_duplicate_files = () => {
  let files = DOM.els(`.picker_file`)
  let names = []

  for (let file of files) {
    let file_length = file.files.length

    if (file_length === 0) {
      continue
    }

    let name = file.files[0].name

    if (names.includes(name)) {
      App.reset_file(file)
    }

    names.push(name)
  }
}

App.check_files_used = () => {
  let files = DOM.els(`.picker_file`)

  for (let file of files) {
    if (App.is_empty_input(file)) {
      file.parentElement.classList.add(`unused`)
    }
    else {
      file.parentElement.classList.remove(`unused`)
    }
  }

  let c = DOM.el(`#pickers`)

  if ((files.length === 1) && (files[0].files.length === 0)) {
    c.classList.add(`empty`)
  }
  else {
    c.classList.remove(`empty`)
  }
}

App.remove_all_pickers = () => {
  let files = DOM.els(`.picker_file`)

  for (let file of files) {
    App.remove_picker(file.parentElement, false)
  }

  App.reset_image()
}

App.check_total_size = () => {
  let files = DOM.els(`.picker_file`)
  let total = 0

  for (let file of files) {
    if (file.files.length === 0) {
      continue
    }

    total += file.files[0].size
  }

  return total <= App.max_size
}

App.setup_pickers = () => {
  let add_picker_btn = DOM.el(`#add_picker_btn`)

  if (add_picker_btn) {
    DOM.ev(add_picker_btn, `click`, (e) => {
      App.add_picker(true)
    })
  }

  let remove_picker_btn = DOM.el(`#remove_picker_btn`)

  if (remove_picker_btn) {
    DOM.ev(remove_picker_btn, `click`, (e) => {
      App.remove_picker()
    })

    DOM.ev(remove_picker_btn, `middle_click`, (e) => {
      App.remove_all_pickers()
    })
  }

  if (App.is_user && App.upload_enabled) {
    App.add_picker()
  }
}

App.check_media_magic = (what) => {
  if (!App[`${what}_magic_enabled`]) {
    return false
  }

  let checkbox = DOM.el(`#${what}_magic`)

  if (!checkbox) {
    return false
  }

  let files = App.get_active_files()

  if (files.length !== 1) {
    return false
  }

  let file = files[0].files[0]
  let min_size = App[`${what}_magic_min_size`]

  if ((min_size > 0) && (file.size < min_size)) {
    return false
  }

  if (!App[`is_${what}`](file, false)) {
    return false
  }

  return App[`is_lossless_${what}`](file)
}

App.check_album_magic = () => {
  if (!App.album_magic_enabled) {
    return false
  }

  let checkbox = DOM.el(`#album_magic`)

  if (!checkbox) {
    return false
  }

  let audio_count = 0

  for (let file of App.get_active_files()) {
    let current = file.files[0]

    if (App.is_audio(current)) {
      audio_count++
    }
    else {
      return false
    }
  }

  return audio_count > 1
}

App.check_visual_magic = () => {
  if (!App.visual_magic_enabled) {
    return false
  }

  let checkbox = DOM.el(`#visual_magic`)

  if (!checkbox) {
    return false
  }

  let image_count = 0
  let audio_count = 0

  for (let file of App.get_active_files()) {
    let current = file.files[0]

    if (App.is_image(current)) {
      image_count++
    }
    else if (App.is_audio(current)) {
      audio_count++
    }
    else {
      return false
    }
  }

  // One or more images (slideshow) plus one or more audio tracks
  return (image_count >= 1) && (audio_count >= 1)
}

App.check_gif_magic = () => {
  if (!App.gif_magic_enabled) {
    return false
  }

  let checkbox = DOM.el(`#gif_magic`)

  if (!checkbox) {
    return false
  }

  let image_count = 0

  for (let file of App.get_active_files()) {
    let current = file.files[0]

    if (App.is_image(current, false)) {
      image_count++
    }
    else {
      return false
    }
  }

  return image_count >= 2
}

// Reset all hidden magic checkboxes so stale selections never carry over.
App.clear_magic_checkboxes = () => {
  let names = [`image`, `audio`, `video`, `album`, `visual`, `gif`]

  for (let name of names) {
    let cb = DOM.el(`#${name}_magic`)

    if (cb) {
      cb.checked = false
    }
  }
}

// Toggle the animated glow on the More button whenever any magic effect applies.
// Check whether a specific kind of magic applies to the current files.
App.check_magic_kind = (what) => {
  if (what === `album`) {
    return App.check_album_magic()
  }

  if (what === `visual`) {
    return App.check_visual_magic()
  }

  if (what === `gif`) {
    return App.check_gif_magic()
  }

  return App.check_media_magic(what)
}

// Fingerprint of the active files so a magic choice only applies to the files it was made for.
App.files_signature = () => {
  return App.get_active_files().map((input) => {
    let file = input.files[0]
    return `${file.name}:${file.size}:${file.type}`
  }).join(`|`)
}

// Set the hidden magic checkbox right before the form is sent.
// The choice survives the captcha step, but is dropped if the files changed since.
App.apply_magic_choice = () => {
  App.clear_magic_checkboxes()
  let choice = App.magic_choice

  if (!choice || (choice.signature !== App.files_signature())) {
    return
  }

  if (!App.check_magic_kind(choice.what)) {
    return
  }

  let cb = DOM.el(`#${choice.what}_magic`)

  if (cb) {
    cb.checked = true
  }
}

App.update_magic_indicator = () => {
  let btn = DOM.el(`#actions_btn`)

  if (!btn) {
    return
  }

  let eligible = App.check_all_magic()
  btn.classList.toggle(`magic_ready`, eligible)
  btn.title = eligible ? `More actions (Magic available)` : `More actions`
}

App.check_all_magic = () => {
  if (!App.magic_enabled || !App.is_mage) {
    return false
  }

  let zip = DOM.el(`#zip`)

  if (zip && zip.checked) {
    return false
  }

  if (App.get_texts().length) {
    return false
  }

  return Boolean(
    App.check_album_magic() ||
    App.check_visual_magic() ||
    App.check_gif_magic() ||
    App.check_media_magic(`image`) ||
    App.check_media_magic(`audio`) ||
    App.check_media_magic(`video`),
  )
}

App.check_magic = () => {
  if (!App.magic_enabled || !App.is_mage) {
    return true
  }

  if (DOM.el(`#zip`).checked) {
    return true
  }

  if (App.get_texts().length) {
    return true
  }

  function check_media(what, msg) {
    if (!App.check_magic_kind(what)) {
      return false
    }

    let confirm_args = {
      message: `Do <b>${what}</b> magic?\n${msg}`,
      question: false,
      callback_yes: () => {
        App.magic_choice = {what, signature: App.files_signature()}

        App.submit_form(true, {
          make_file: false,
          check_magic: false,
        })
      },
      callback_no: () => {
        App.magic_choice = null

        App.submit_form(true, {
          make_file: false,
          check_magic: false,
        })
      },
      yes: `Do that`,
      no: `Just Upload`,
    }

    App.confirmbox(confirm_args)
    return true
  }

  if (check_media(`image`,
    `This means the image will be converted to a jpg`)) {
    return false
  }

  if (check_media(`audio`,
    `This means the audio will be converted to an mp3`)) {
    return false
  }

  if (check_media(`video`,
    `This means the video will be converted to an mp4`)) {
    return false
  }

  if (check_media(`album`,
    `This means the audio tracks will be joined into an mp3`)) {
    return false
  }

  if (check_media(`visual`,
    `This means the audio tracks will be joined into an mp4 slideshow of the image(s)`)) {
    return false
  }

  if (check_media(`gif`,
    `This means the images will be joined into a gif`)) {
    return false
  }

  return true
}

App.uploading = () => {
  App.flash(`Upload in progress`)
  document.title = document.title + ` | Uploading`
}

App.set_title = (title) => {
  let input = DOM.el(`#title`)

  if (input) {
    input.value = title.trim()
  }
}

App.check_file_media = (file) => {
  if (!file) {
    App.reset_file()
    return
  }

  let the_file = file.files[0]

  if (!the_file) {
    App.reset_file()
    return
  }

  let image = DOM.el(`#image`)
  let video = DOM.el(`#video`)

  if (App.is_image(the_file)) {
    if (!image) {
      return
    }

    App.reset_video()
    App.revoke_media_url()
    App.media_object_url = URL.createObjectURL(the_file)
    image.classList.remove(`banner`)
    image.src = App.media_object_url
    DOM.show(image)
    App.media_picker = file
  }
  else if (App.is_audio(the_file) || App.is_video(the_file)) {
    if (!video) {
      return
    }

    if (image) {
      DOM.hide(image)
    }

    App.revoke_media_url()
    App.media_object_url = URL.createObjectURL(the_file)
    video.src = App.media_object_url
    DOM.show(video)
    App.media_picker = file
  }
}

App.get_file_title = (file) => {
  let split = file.name.split(`.`)
  let name = split.length > 1 ? split.slice(0, -1).join(`.`) : file.name
  name = name.replace(/\(\d{1,2}\)/g, ``)
  name = name.replace(/[_\-.]/g, ` `)
  name = name.replace(/\s+/g, ` `).trim()
  return name
}

App.setup_zip = () => {
  let zip = DOM.el(`#zip_container`)
  let zip_input = DOM.el(`#zip`)

  if (zip && zip_input) {
    DOM.ev(zip, `click`, (e) => {
      if (e.target.id === `zip`) {
        return
      }

      zip_input.click()
    })

    DOM.ev(zip_input, `change`, () => {
      App.update_magic_indicator()
    })
  }
}

App.setup_submit = () => {
  let submit_btn = DOM.el(`#submit_btn`)

  if (submit_btn) {
    DOM.ev(submit_btn, `click`, (e) => {
      App.submit_form()
    })

    DOM.ev(submit_btn, `middle_click`, (e) => {
      App.remove_picker()
    })
  }
}

App.setup_non_user = () => {
  let login_btn = DOM.el(`#login_btn`)

  if (login_btn) {
    DOM.ev(login_btn, `click`, (e) => {
      App.location(`/login`)
    })
  }

  let register_btn = DOM.el(`#register_btn`)

  if (register_btn) {
    DOM.ev(register_btn, `click`, (e) => {
      App.location(`/register`)
    })
  }
}

App.setup_menu = () => {
  let menu_btn = DOM.el(`#menu_btn`)

  if (menu_btn) {
    App.setup_menu_opts(false)

    DOM.evs(menu_btn, [`click`, `middle_click`], (e) => {
      App.msg_show(`menu`)
    })
  }
}

App.setup_image = () => {
  let image = DOM.el(`#image`)

  if (image) {
    App.update_banner_tint()
    App.reset_image()

    DOM.ev(image, `click`, (e) => {
      if (!App.is_user) {
        App.login_feedback()
        return
      }

      App.file_trigger()
    })

    DOM.evs(image, [`error`, `middle_click`], (e) => {
      App.reset_file()
    })
  }
}

// Tint banners toward the theme accent.
// Unless banner_tint_all is set, the default theme is skipped since banners are assumed to be made for it.
App.update_banner_tint = () => {
  let image = DOM.el(`#image`)

  if (!image) {
    return
  }

  let theme = App.get_saved_theme() || App.theme
  let skip = !App.banner_tint_all && (theme === App.theme)
  image.classList.toggle(`tinted`, Boolean(App.banner_tint) && !skip)
}

App.setup_video = () => {
  let video = DOM.el(`#video`)

  if (video) {
    DOM.evs(video, [`error`, `middle_click`], (e) => {
      App.reset_file()
    })
  }
}

App.setup_dragdrop = () => {
  // Counts nested dragenter/dragleave pairs so the highlight doesn't flicker over child elements
  let drag_depth = 0

  let is_file_drag = (e) => {
    return e.dataTransfer && Array.from(e.dataTransfer.types).includes(`Files`)
  }

  let set_dragging = (on) => {
    document.body.classList.toggle(`dragging_files`, on && App.is_user && App.upload_enabled)
  }

  DOM.ev(document, `dragenter`, (e) => {
    if (!is_file_drag(e)) {
      return
    }

    drag_depth += 1
    set_dragging(true)
  })

  DOM.ev(document, `dragleave`, (e) => {
    if (!is_file_drag(e)) {
      return
    }

    drag_depth = Math.max(0, drag_depth - 1)

    if (drag_depth === 0) {
      set_dragging(false)
    }
  })

  DOM.ev(document, `dragover`, (e) => {
    e.preventDefault()
  })

  DOM.ev(document, `drop`, (e) => {
    e.preventDefault()
    drag_depth = 0
    set_dragging(false)

    if (!App.is_user || !App.upload_enabled) {
      return
    }

    let input
    let files = e.dataTransfer.files
    let picker = e.target.closest(`.picker`)

    if (picker) {
      input = picker.querySelector(`.picker_file`)
    }

    if (files && (files.length > 0)) {
      if (!input) {
        input = App.get_empty_picker()
      }

      if (!input) {
        return
      }

      let dataTransfer = new DataTransfer()

      for (let file of files) {
        dataTransfer.items.add(file)
      }

      input.files = dataTransfer.files
      App.check_multi_files(input)
      App.on_picker_change()
    }
  })
}

App.get_texts = () => {
  let texts = []
  let pastebins = DOM.els(`.pastebin`)

  for (let pastebin of pastebins) {
    if (pastebin.value.trim()) {
      texts.push(pastebin.value)
    }
  }

  return texts
}

App.setup_keys = (e) => {
  function action_1() {
    App.submit_form()
  }

  function action_2(e) {
    if (e.ctrlKey || e.shiftKey) {
      App.submit_form()
    }
  }

  DOM.ev(document, `keydown`, (e) => {
    if (e.key === `Enter`) {
      if ([`title`].includes(e.target.id)) {
        action_1(e)
      }
      else if ((e.target.id === `solution`) && !e.ctrlKey) {
        e.preventDefault()
        action_1(e)
      }
      else if ([`description`].includes(e.target.id)) {
        action_2(e)
      }
      else if ([`pastebin_filename`].some(cls => e.target.classList.contains(cls))) {
        action_1(e)
      }
      else if ([`pastebin`].some(cls => e.target.classList.contains(cls))) {
        action_2(e)
      }
    }
  })
}

App.setup_pastebin = () => {
  let menu_text = DOM.el(`#menu_text`)

  if (menu_text) {
    DOM.ev(menu_text, `click`, (e) => {
      App.add_pastebin()
    })

    DOM.ev(menu_text, `middle_click`, (e) => {
      App.remove_pastebin()
    })
  }
}

App.num_pastebins = () => {
  return DOM.els(`.pastebin_container`).length
}

App.add_pastebin = () => {
  if (App.check_max_files()) {
    return
  }

  let t = DOM.el(`#template_pastebin`)
  let c = DOM.create(`div`, `pastebin_container`)
  c.innerHTML = t.innerHTML
  let main = DOM.el(`#pastebins`)
  main.appendChild(c)
  let max = DOM.el(`.pastebin_max`, c)

  DOM.ev(max, `click`, (e) => {
    App.toggle_max_pastebin(c)
  })

  let remove = DOM.el(`.pastebin_remove`, c)

  DOM.ev(remove, `click`, (e) => {
    App.remove_pastebin(c)
  })

  let clear = DOM.el(`.pastebin_clear`, c)

  DOM.ev(clear, `click`, (e) => {
    App.clear_pastebin(c)
  })

  let text = DOM.el(`.pastebin`, c)

  DOM.ev(text, `input`, () => {
    App.update_magic_indicator()
  })

  DOM.ev(text, `blur`, () => {
    text.value = App.untab_string(text.value)
    App.update_magic_indicator()
  })

  DOM.show(main)
  App.to_bottom()
  text.focus()
  return c
}

App.remove_pastebin = (c) => {
  let pastebins = DOM.els(`.pastebin_container`)
  let length = pastebins.length

  if (!length) {
    return
  }

  if (c) {
    c.remove()
  }
  else {
    pastebins.at(-1).remove()
  }

  if (length === 1) {
    DOM.hide(`#pastebins`)
  }

  App.update_magic_indicator()
}

App.toggle_max_pastebin = (c) => {
  c.classList.toggle(`max`)
  App.focus_pastebin(c)
}

App.clear_pastebin = (c) => {
  let pastebin = DOM.el(`.pastebin`, c)
  pastebin.value = ``
  App.update_magic_indicator()
  App.focus_pastebin(c)
}

App.focus_pastebin = (c) => {
  let pastebin = DOM.el(`.pastebin`, c)

  if (pastebin) {
    pastebin.focus()
  }
}

App.focus_title = () => {
  if (App.is_touch()) {
    return
  }

  let title = DOM.el(`#title`)

  if (title) {
    title.focus()
  }
}

App.setup_description = () => {
  let title = DOM.el(`#title`)

  if (title) {
    DOM.ev(title, `input`, () => {
      App.make_file_declined = false
    })
  }

  let description = DOM.el(`#description`)

  if (description) {
    DOM.ev(description, `input`, () => {
      App.make_file_declined = false
    })

    DOM.ev(description, `blur`, (e) => {
      description.value = App.untab_string(description.value)
    })
  }
}

App.check_multi_files = (input) => {
  let empty = App.get_empty_picker(false)

  if (input.files.length <= 1) {
    App.reflect_file(input)

    if (!empty) {
      App.add_picker()
    }

    return
  }

  let files = Array.from(input.files)
  let data_transfer = new DataTransfer()
  data_transfer.items.add(files[0])
  input.files = data_transfer.files
  files.shift()

  for (let file of files) {
    let picker
    let empty = App.get_empty_picker(false)

    if (empty) {
      picker = empty
    }
    else {
      picker = App.add_picker()
    }

    if (picker) {
      let new_data_transfer = new DataTransfer()
      new_data_transfer.items.add(file)
      picker.files = new_data_transfer.files
      App.file_title(picker)
    }
  }

  App.reflect_file()
  empty = App.get_empty_picker(false)

  if (!empty) {
    App.add_picker()
  }
}

App.file_title = (input) => {
  let file = input.files[0]

  if (!file) {
    input.title = ``
    return
  }

  input.title = `${file.name} | ${App.size_string(file.size)}`
}

App.ask_make_file = () => {
  let confirm_args = {
    message: `Turn this into a file`,
    callback_yes: () => {
      let c = App.add_pastebin()
      let filename = DOM.el(`.pastebin_filename`, c)
      let pastebin = DOM.el(`.pastebin`, c)
      filename.value = App.get_title()
      pastebin.value = App.untab_string(App.get_description())
      App.clear_title()
      App.clear_description()
      App.update_magic_indicator()
    },
    callback_no: () => {
      App.make_file_declined = true

      App.submit_form(true, {
        make_file: false,
      })
    },
  }

  App.confirmbox(confirm_args)
  return true
}

App.get_title = () => {
  let el = DOM.el(`#title`)
  return el ? el.value.trim() : ``
}

App.get_description = () => {
  let el = DOM.el(`#description`)
  return el ? el.value : ``
}

App.clear_title = () => {
  let title = DOM.el(`#title`)

  if (title) {
    title.value = ``
  }
}

App.clear_description = () => {
  let description = DOM.el(`#description`)

  if (description) {
    description.value = ``
  }
}

App.add_drag_events = (el) => {
  el.setAttribute(`draggable`, `true`)

  DOM.ev(el, `dragstart`, (e) => {
    App.dragged_picker = el
    App.drag_y = e.clientY
  })

  DOM.ev(el, `dragend`, (e) => {
    App.dragged_picker = undefined
  })

  DOM.ev(el, `dragenter`, (e) => {
    App.drag_y = e.clientY
  })

  DOM.ev(el, `drop`, (e) => {
    if (e.dataTransfer && e.dataTransfer.files && (e.dataTransfer.files.length > 0)) {
      return
    }

    e.preventDefault()
    e.stopPropagation()

    // Only reorder when a picker is being dragged (not text, links, etc.)
    if (!App.dragged_picker) {
      return
    }

    let direction = e.clientY > App.drag_y ? `down` : `up`
    let target = e.target.closest(`.picker`)

    if (!target) {
      return
    }

    if (direction === `up`) {
      target.before(App.dragged_picker)
    }
    else if (direction === `down`) {
      target.after(App.dragged_picker)
    }
  })
}

App.get_used_pickers = () => {
  let pickers = DOM.els(`.picker`)
  let used = []

  for (let picker of pickers) {
    let file = DOM.el(`input`, picker)

    if (!App.is_empty_input(file)) {
      used.push(picker)
    }
  }

  return used
}

App.get_last_used_picker = (get_input = false) => {
  let used = App.get_used_pickers()

  if (used) {
    let picker = used.at(-1)

    if (picker && get_input) {
      return DOM.el(`input`, picker)
    }

    return picker
  }
}

App.update_size = () => {
  let el = DOM.el(`#file_size`)

  if (!el) {
    return
  }

  let used = App.get_used_pickers()

  if (used.length === 0) {
    el.innerHTML = `Max: ${App.max_size_str} MB`
    return
  }

  let total = App.get_total_file_size()
  el.innerHTML = `<b>${total}</b>&nbsp;&nbsp;of&nbsp;&nbsp;${App.max_size_str} MB`
}

App.get_total_file_size = () => {
  let files = DOM.els(`.picker_file`)
  let bytes = 0

  for (let input of files) {
    for (let file of input.files) {
      bytes += file.size
    }
  }

  // Decimal MB, matching the server's max_size (MB * 1,000,000)
  let mb = bytes / 1_000_000
  return mb.toFixed(2)
}

App.check_max_files = () => {
  let num_pickers = App.num_pickers()
  let num_pastebins = App.num_pastebins()
  return (num_pickers + num_pastebins) >= App.max_upload_files
}

App.setup_actions = () => {
  let actions_btn = DOM.el(`#actions_btn`)

  if (!actions_btn) {
    return
  }

  DOM.ev(actions_btn, `click`, (e) => {
    App.msg_show(`upload`)
  })

  App.setup_upload_opts()
}

App.sort_files = () => {
  let c = DOM.el(`#pickers`)
  let pickers = DOM.els(`.picker`)
  let used = []
  let empty = []

  for (let picker of pickers) {
    let input = DOM.el(`.picker_file`, picker)

    if (App.is_empty_input(input)) {
      empty.push(picker)
    }
    else {
      used.push({
        el: picker,
        name: input.files[0].name,
      })
    }
  }

  used.sort((a, b) => {
    return a.name.localeCompare(b.name, undefined, {
      numeric: true,
      sensitivity: `base`,
    })
  })

  for (let item of used) {
    c.appendChild(item.el)
  }

  for (let picker of empty) {
    c.appendChild(picker)
  }
}