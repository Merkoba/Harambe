App.init = () => {
  App.date_ms = App.post.date * 1000
  App.image_expanded = false
  App.modal_image_container_id = `#Msg-content-container-modal_image`
  App.modal_image_scroll_step = 80
  App.editor_lines = 25
  App.max_on = false
  App.description_expanded = false
  let edit = DOM.el(`#edit`)

  if (edit) {
    App.setup_edit_post_opts()

    DOM.ev(edit, `click`, () => {
      App.edit_post()
    })

    DOM.ev(edit, `middle_click`, (e) => {
      App.delete_post()
    })

    DOM.ev(edit, `contextmenu`, (e) => {
      App.edit_post()
      e.preventDefault()
    })
  }

  DOM.ev(document, `click`, () => App.init_audio_context(), {once: true})
  DOM.ev(document, `keydown`, () => App.init_audio_context(), {once: true})
  DOM.ev(document, `touchstart`, () => App.init_audio_context(), {once: true})
  DOM.ev(document, `play`, () => App.init_audio_context(), {once: true})
  App.start_embed()

  DOM.ev(document, `dragover`, (e) => {
    e.preventDefault()
  })

  DOM.ev(document, `drop`, (e) => {
    e.preventDefault()
    let files = e.dataTransfer.files

    if (files && (files.length > 0)) {
      App.location(`/`)
    }
  })

  App.setup_scrollers()
  App.setup_date()

  DOM.ev(window, `resize`, () => {
    if (App.max_on) {
      App.resize_max()
      App.check_max_editor()
    }

    if (App.msg_image && App.msg_image.is_open()) {
      App.update_modal_image_title()

      if (App.update_modal_image_rotation) {
        App.update_modal_image_rotation()
      }
    }
  })

  let user_opts = DOM.el(`#template_user_opts`)

  if (user_opts) {
    App.setup_user_opts()
  }

  let uploader = DOM.el(`#uploader`)

  if (uploader) {
    DOM.ev(uploader, `click`, () => {
      App.show_user_opts(App.post.user_id, App.post.uploader_str || uploader.title || uploader.textContent)
    })

    DOM.ev(uploader, `middle_click`, (e) => {
      App.show_user_opts(App.post.user_id, App.post.uploader_str || uploader.title || uploader.textContent)
    })
  }

  let menu = DOM.el(`#menu`)

  if (menu) {
    App.setup_menu_opts()

    DOM.evs(menu, [`click`, `middle_click`], () => {
      App.msg_show(`menu`)
    })

    DOM.ev(menu, `contextmenu`, (e) => {
      App.msg_show(`menu`)
      e.preventDefault()
    })
  }

  let explore_btn = DOM.el(`#explore`)

  if (explore_btn) {
    DOM.ev(explore_btn, `click`, () => {
      App.show_explore(`menu`, false)
    })

    DOM.ev(explore_btn, `middle_click`, (e) => {
      App.random_action(`any`)
    })

    DOM.ev(explore_btn, `contextmenu`, (e) => {
      App.show_explore(`menu`, false)
      e.preventDefault()
    })
  }

  let vol_btn = DOM.el(`#volume`)

  if (vol_btn) {
    DOM.ev(vol_btn, `click`, () => {
      App.show_volume()
    })

    DOM.ev(vol_btn, `wheel`, (e) => {
      if (e.deltaY < 0) {
        App.volume_up()
      }
      else {
        App.volume_down()
      }

      e.preventDefault()
    })

    DOM.ev(vol_btn, `middle_click`, (e) => {
      App.toggle_volume()
      e.preventDefault()
    })

    DOM.ev(vol_btn, `contextmenu`, (e) => {
      App.show_volume()
      e.preventDefault()
    })
  }

  let play_btn = DOM.el(`#play`)

  if (play_btn) {
    DOM.ev(play_btn, `click`, () => {
      App.toggle_play()
    })

    DOM.ev(play_btn, `middle_click`, (e) => {
      App.pause_video()
    })

    DOM.ev(play_btn, `contextmenu`, (e) => {
      App.toggle_play()
      e.preventDefault()
    })
  }

  let file_btn = DOM.el(`#file_button`)

  if (file_btn) {
    DOM.ev(file_btn, `click`, () => {
      if (App.post.zip_embed) {
        App.show_zip_file_menu()
      }
      else {
        App.download_file()
      }
    })

    DOM.ev(file_btn, `middle_click`, (e) => {
      App.download_file(true)
    })

    DOM.ev(file_btn, `contextmenu`, (e) => {
      App.msgbox(file_btn.dataset.href)
      e.preventDefault()
    })
  }

  let title = DOM.el(`#title`)

  if (title) {
    DOM.ev(title, `click`, () => {
      if (App.is_touch() && title.classList.contains(`expanded`)) {
        App.collapse_title()
      }
      else {
        App.expand_title()
      }
    })
  }

  let cmd = DOM.el(`#cmd`)

  if (cmd) {
    DOM.ev(cmd, `click`, () => {
      App.show_commands()
    })
  }

  let cast = DOM.el(`#cast`)

  if (cast) {
    DOM.ev(cast, `click`, () => {
      App.handle_cast()
    })
  }

  let desc_more = DOM.el(`#description_more`)

  if (desc_more) {
    DOM.ev(desc_more, `click`, () => {
      App.expand_description()
    })
  }

  let description = DOM.el(`#description`)

  if (description) {
    DOM.ev(description, `click`, (e) => {
      let cmd_link = e.target.closest(`.cmd_link`)

      if (cmd_link && App.multimedia_embed() && !e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey) {
        e.preventDefault()
        e.stopPropagation()
        App.apply_cmd_spec(cmd_link.dataset.cmd)
      }
    })
  }

  App.setup_reactions()
  App.format_description()
  App.setup_video()
  App.apply_url_effects()
  App.create_title_debouncer()
}

App.edit_title = () => {
  let prompt_args = {
    placeholder: `Edit Title`,
    value: App.post.title || App.post.original,
    max: App.max_title_length,
    clean: true,
    callback: async (title) => {
      title = title.trim()

      if (!title || (title === App.post.title)) {
        return
      }

      if (App.contains_url(title)) {
        App.popmsg(`Title can't contain a URL`)
        return
      }

      let ids = [App.post.id]
      let response = await App.post_json(`/edit_title`, {ids, title}, `Editing`)

      if (!response) {
        return
      }

      if (response.redirected) {
        App.location(response.url)
        return
      }

      if (response.ok) {
        let json = await App.json(response)
        App.post.title = json.title
        let title_el = DOM.el(`#title`)
        let new_title = App.post.title || App.post.original

        if (title_el) {
          title_el.textContent = new_title
          title_el.title = new_title
        }

        document.title = App.post.title || App.post.name
      }
      else {
        App.feedback(response)
      }
    },
  }

  App.prompt_text(prompt_args)
}

App.edit_description = () => {
  let prompt_args = {
    placeholder: `Edit Description`,
    value: App.post.description,
    max: App.max_description_length,
    multi: true,
    clean: true,
    callback: async (description) => {
      description = description.trimEnd()

      if (description === App.post.description) {
        return
      }

      if (App.post.mtype === `mode/talk`) {
        if (!description) {
          App.popmsg(`Description can't be empty`)
          return
        }
      }

      let ids = [App.post.id]
      let response = await App.post_json(`/edit_description`, {ids, description}, `Editing`)

      if (!response) {
        return
      }

      if (response.redirected) {
        App.location(response.url)
        return
      }

      if (response.ok) {
        let json = await App.json(response)
        App.post.description = json.description
        App.format_description()
      }
      else {
        App.feedback(response)
      }
    },
  }

  App.prompt_text(prompt_args)
}

App.edit_filename = () => {
  let prompt_args = {
    placeholder: `Edit Filename`,
    value: App.post.original_full,
    max: App.max_filename_length,
    clean: true,
    callback: async (filename) => {
      filename = filename.trim()

      if (filename === App.post.original_full) {
        return
      }

      if (!filename) {
        App.popmsg(`Filename can't be empty`)
        return
      }

      let ids = [App.post.id]
      let response = await App.post_json(`/edit_filename`, {ids, filename}, `Editing`)

      if (!response) {
        return
      }

      if (response.redirected) {
        App.location(response.url)
        return
      }

      if (response.ok) {
        let json = await App.json(response)

        let old_ext = (App.post.original_full || ``).includes(`.`)
          ? App.post.original_full.split(`.`).at(-1).toLowerCase()
          : ``

        let new_ext = (json.ext || ``).toLowerCase()

        if (new_ext && (new_ext !== old_ext)) {
          App.reload()
          return
        }

        if (json.original) {
          App.post.original = json.original
        }

        if (json.original_full) {
          App.post.original_full = json.original_full
        }

        let file_btn = DOM.el(`#file_button`)

        if (file_btn && App.post.original_full) {
          file_btn.dataset.href = `/${App.file_path}/${App.post.name}/${App.post.original_full}`
          file_btn.title = App.post.original_full
        }

        if (!App.post.title) {
          let title_el = DOM.el(`#title`)

          if (title_el) {
            title_el.textContent = App.post.original
            title_el.title = App.post.original
          }

          document.title = App.post.original || App.post.name
        }
      }
      else {
        App.feedback(response)
      }
    },
  }

  App.prompt_text(prompt_args)
}

App.delete_post = () => {
  let confirm_args = {
    message: `Delete this post`,
    callback_yes: () => {
      App.do_delete_post()
    },
  }

  App.confirmbox(confirm_args)
}

App.do_delete_post = async () => {
  let post_id = App.post.id
  let response = await App.post_json(`/delete_post`, {post_id})

  if (!response) {
    return
  }

  if (response.redirected) {
    App.location(response.url)
    return
  }

  if (response.ok) {
    let icon = App.icon(`deleted`)
    let title_el = DOM.el(`#title`)

    if (title_el) {
      title_el.textContent = `DELETED ${icon}`
    }

    document.title = `DELETED`
    let edit_el = DOM.el(`#edit`)

    if (edit_el) {
      DOM.hide(edit_el)
    }
  }
  else {
    App.feedback(response)
  }
}

App.update_date = () => {
  let [str, level] = App.timeago(App.date_ms)

  if (level > 1) {
    DOM.el(`#ago`).textContent = str
  }
}

// Returns true if the Flash player may fetch this URL with this HTTP method.
App.flash_fetch_allowed = (raw_url, method) => {
  let url

  try {
    url = new URL(raw_url, window.location.href)
  }
  catch (err) {
    return false
  }

  // Other sites never receive this site's cookies, so they are harmless here.
  if (url.origin !== window.location.origin) {
    return true
  }

  if (method.toUpperCase() !== `GET`) {
    return false
  }

  // On this site, only Ruffle's own assets and the SWF of this post are reachable.
  let file_path = `/${App.file_path}/${App.post.name}`
  return url.pathname.startsWith(`/static/ruffle/`) || (url.pathname === file_path)
}

// SECURITY: Ruffle runs uploaded SWFs inside this page, and Flash networking
// (URLLoader, sendToURL, FileReference...) ends up in window.fetch with the
// viewer's session cookie. Without this gate, a crafted SWF could call the JSON
// API as whoever opens the post (e.g. an admin) and read the responses.
// It must be installed before ruffle.js loads so Ruffle never sees the real fetch.
App.restrict_flash_network = () => {
  if (App.flash_network_restricted) {
    return
  }

  App.flash_network_restricted = true

  window.fetch = (input, init) => {
    let is_request = (typeof Request === `function`) && (input instanceof Request)
    let raw_url = is_request ? input.url : String(input)
    let method = (init && init.method) || (is_request && input.method) || `GET`

    if (!App.flash_fetch_allowed(raw_url, String(method))) {
      App.print_error(`Blocked Flash request: ${raw_url}`)
      return Promise.reject(new TypeError(`Request blocked`))
    }

    return App.fetch(input, init)
  }
}

App.start_flash = async () => {
  App.restrict_flash_network()
  await App.load_script(`/static/ruffle/ruffle.js`)
  let ruffle = window.RufflePlayer.newest()
  let player = ruffle.createPlayer()
  player.id = `flash`
  player.style.width = `800px`
  player.style.height = `600px`
  let container = DOM.el(`#flash_container`)
  container.appendChild(player)

  // SECURITY: Uploaded SWFs are untrusted, so they get no JavaScript bridge and
  // can't navigate the page or submit forms (which would carry the session cookie).
  player.ruffle().load({
    url: `/${App.file_path}/${App.post.name}`,
    allowScriptAccess: false,
    allowNetworking: `none`,
    openUrlMode: `deny`,
  })
}

App.ensure_modal_image = () => {
  let img = DOM.el(`#modal_image`)

  if (img && !img.getAttribute(`src`) && img.dataset.src) {
    img.src = img.dataset.src
  }
}

App.show_modal_image = () => {
  App.close_corner_msg()
  App.ensure_modal_image()
  App.msg_image.show()
}

App.hide_modal_image = () => {
  App.msg_image.close()
}

App.toggle_modal_image = () => {
  App.ensure_modal_image()
  App.msg_image.toggle()
}

App.copy_all_text = () => {
  App.copy_to_clipboard(App.post.text || ``)
}

App.select_all_text = () => {
  if (App.editor) {
    App.editor.selectAll()
    return
  }

  let markdown = DOM.el(`#markdown`)

  if (markdown) {
    App.select_all(markdown)
  }
}

// Return the id of the element the Max button resizes ('' when the post has none).
App.get_max_type = () => {
  let max = DOM.el(`#max`)
  return max ? max.dataset.max_type || `` : ``
}

App.toggle_max = (max_on) => {
  let what = App.get_max_type()
  let el = what ? DOM.el(`#${what}`) : null

  // Posts without a resizable embed (talk, url, zip) have nothing to maximize
  if (!el) {
    return
  }

  let details = DOM.el(`#details`)
  let buttons = DOM.el(`#text_buttons`)

  if (max_on !== undefined) {
    App.max_on = max_on
  }
  else {
    App.max_on = !App.max_on
  }

  if (App.max_on) {
    App.max_og_width = el.style.width
    App.max_og_height = el.style.height
    App.max_og_max_width = el.style.maxWidth
    App.max_og_max_height = el.style.maxHeight
    el.style.width = ``
    el.style.height = ``
    el.style.maxWidth = ``
    el.style.maxHeight = ``
  }
  else {
    el.style.width = App.max_og_width
    el.style.height = App.max_og_height
    el.style.maxWidth = App.max_og_max_width
    el.style.maxHeight = App.max_og_max_height
  }

  if (App.max_on) {
    DOM.hide(details)

    if (buttons) {
      DOM.hide(buttons)
    }

    el.classList.add(`max`)
    App.resize_max()
  }
  else {
    DOM.show(details)

    if (buttons) {
      DOM.show(buttons)
    }

    el.classList.remove(`max`)
  }

  App.check_max_editor()
}

App.resize_max = () => {
  let w_width = window.innerWidth
  let main = DOM.el(`#main`)
  let left_space = main.getBoundingClientRect().left
  let vwidth = w_width - left_space - 20
  let vheight = App.viewport_height()
  let embed_top = DOM.el(`.embed`).getBoundingClientRect().top
  let mheight = App.is_mobile() ? Math.max(220, vheight - Math.max(0, embed_top) - 10) : vheight - embed_top
  App.set_css_var(`max_width`, `${vwidth}px`)
  App.set_css_var(`max_height`, `${mheight}px`)
}

// Returns true when expanding the modal image to full width would overflow vertically.
App.can_expand_modal_image = () => {
  if (!App.msg_image || !App.msg_image.is_open()) {
    return false
  }

  let img = DOM.el(`#modal_image`)
  let container = DOM.el(`#modal_image_container`)

  if (!img || !container) {
    return false
  }

  let rotation = parseInt(img.dataset.rotation || 0)

  if ((Math.abs(rotation) % 180) === 90) {
    return false
  }

  // Measure against the untitled modal height since the titlebar hides on expand.
  let win = App.msg_image.window
  let cw = container.clientWidth
  let ch = win ? Math.min(win.clientHeight, 1600) : container.clientHeight

  if ((cw <= 0) || (ch <= 0)) {
    return false
  }

  let post_img = DOM.el(`#image`)
  let nat_w = img.naturalWidth || (post_img && post_img.naturalWidth) || 0
  let nat_h = img.naturalHeight || (post_img && post_img.naturalHeight) || 0

  if ((nat_w <= 0) || (nat_h <= 0)) {
    return false
  }

  // Require enough vertical overflow to remain scrollable even after a scrollbar appears.
  let expanded_height = cw * (nat_h / nat_w)
  let threshold = Math.max(24, ch * 0.05)

  return expanded_height > (ch + threshold)
}

// Sets or clears the generic titlebar text (and optional click handler) on the image modal.
App.set_modal_image_title = (text = ``, on_click = null) => {
  if (!App.msg_image) {
    return
  }

  App.modal_image_title_click = typeof on_click === `function` ? on_click : null
  let value = (text || ``).toString().trim()

  if (!value) {
    App.msg_image.set_title(``)
    App.msg_image.hide_titlebar()

    if (App.msg_image.titlebar) {
      App.msg_image.titlebar.classList.remove(`clickable`)
    }

    return
  }

  let el = DOM.create(`span`, ``, `modal_image_title`)
  el.textContent = value
  App.msg_image.set_title(el)

  if (App.msg_image.titlebar) {
    App.msg_image.titlebar.classList.toggle(`clickable`, Boolean(App.modal_image_title_click))
  }

  App.msg_image.show_titlebar()
}

// Clears and hides the image modal titlebar.
App.clear_modal_image_title = () => {
  App.set_modal_image_title(``)
}

// Updates the default expand title while the modal image is unexpanded.
App.update_modal_image_title = () => {
  if (!App.image_expanded && App.can_expand_modal_image()) {
    let is_touch = App.is_touch && App.is_touch()
    let text = is_touch ? `Swipe to expand` : `Scroll to expand`
    App.set_modal_image_title(text, () => App.expand_modal_image())
  }
  else {
    App.clear_modal_image_title()
  }
}

App.expand_modal_image = () => {
  if (App.image_expanded || !App.can_expand_modal_image()) {
    return
  }

  let c = DOM.el(`#modal_image_container`)
  c.classList.add(`expanded`)
  App.image_expanded = true
  App.clear_modal_image_title()
}

App.reset_modal_image = () => {
  App.reset_image_rotation()
  App.unexpand_modal_image()
  App.clear_modal_image_title()
}

App.unexpand_modal_image = () => {
  if (!App.image_expanded) {
    return
  }

  let c = DOM.el(`#modal_image_container`)
  c.classList.remove(`expanded`)
  App.image_expanded = false
}

App.on_image_load = () => {
  let img = DOM.el(`#image`)

  if (img) {
    let w = img.naturalWidth
    let h = img.naturalHeight
    DOM.el(`#resolution`).textContent = `${w} x ${h}`
    DOM.show(`#resolution_container`)

    if (w && h) {
      img.style.setProperty(`--img_ratio`, w / h)
      img.style.setProperty(`--img_natural_width`, `${w}px`)
    }
  }
}

App.toggle_wrap = () => {
  App.storage.wrapped_editor = !App.wrapped()

  App.editor.setOptions({
    wrap: App.wrapped(),
  })

  App.save_storage()
}

App.guess_mode = () => {
  let modelist = ace.require(`ace/ext/modelist`)
  let modes = modelist.modes

  for (let mode of modes) {
    if (App.post.mtype.includes(mode.name)) {
      return mode.mode
    }
  }

  return `ace/mode/text`
}

App.load_script = (src) => {
  App.print_info(`Loading script: ${src}`)

  return new Promise((resolve, reject) => {
    let script = document.createElement(`script`)
    script.src = src
    script.onload = resolve
    script.onerror = reject
    document.head.appendChild(script)
  })
}

App.start_editor = async () => {
  if (!App.post.text) {
    return
  }

  if ([`doc`].includes(App.post.media_type)) {
    return
  }

  let ace_theme = App.get_ace_theme()
  let ace_theme_name = ace_theme.split(`/`).pop()

  let scripts = [
    `/static/ace/ace.js`,
    `/static/ace/ext-modelist.js`,
    `/static/ace/theme-${ace_theme_name}.js`,
  ]

  for (let src of scripts) {
    await App.load_script(src)
  }

  ace.config.set(`basePath`, `/static/ace`)
  App.editor = ace.edit(`editor`)
  App.editor.setTheme(ace_theme)
  let mode = App.guess_mode(App.post.text)
  App.editor.session.setMode(mode)
  App.editor.session.setValue(App.post.text, -1)
  App.editor.setReadOnly(true)
  App.editor.setShowPrintMargin(false)
  let num_lines = App.editor.session.getLength()
  App.editor.renderer.setShowGutter(num_lines > 1)

  App.editor.setOptions({
    wrap: App.wrapped(),
    highlightGutterLine: false,
    showInvisibles: false,
    maxLines: App.editor_lines,
  })
}

App.edit_post = () => {
  App.msg_show(`edit_post`)
}

App.start_embed = () => {
  if (App.post.mtype === `text/markdown`) {
    App.start_markdown()
  }
  else if (App.is_application()) {
    App.start_flash()
  }
  else if (App.post.text) {
    if (App.post.zip_embed) {
      //
    }
    else if (App.post.has_url) {
      if (App.post.youtube_id) {
        App.start_youtube()
      }
      else {
        App.show_url()
      }
    }
    else {
      App.start_editor()
    }
  }

  let image = DOM.el(`#image`)

  if (image) {
    if (image.complete && image.naturalWidth) {
      App.on_image_load()
    }

    DOM.ev(image, `click`, () => {
      App.show_modal_image()
    })

    DOM.ev(image, `wheel`, (e) => {
      if (e.ctrlKey && e.shiftKey) {
        if (e.deltaY < 0) {
          App.increase_media_size()
        }
        else {
          App.decrease_media_size()
        }

        e.preventDefault()
      }
    })
  }

  let max = DOM.el(`#max`)

  if (max) {
    DOM.ev(max, `click`, () => {
      App.toggle_max()
    })

    DOM.ev(max, `middle_click`, (e) => {
      App.reset_media_size()
    })

    DOM.ev(max, `wheel`, (e) => {
      e.preventDefault()

      if (e.deltaY < 0) {
        if (App.max_on) {
          return
        }

        App.increase_media_size()
      }
      else {
        if (App.max_on) {
          App.reset_max()
          return
        }

        App.decrease_media_size()
      }
    })

    DOM.ev(max, `contextmenu`, (e) => {
      App.reset_max()
      e.preventDefault()
    })
  }

  let copy_all = DOM.el(`#copy_all_text`)

  if (copy_all) {
    DOM.ev(copy_all, `click`, () => {
      App.copy_all_text()
    })
  }

  let select_all = DOM.el(`#select_all_text`)

  if (select_all) {
    DOM.ev(select_all, `click`, () => {
      App.select_all_text()
    })
  }

  let toggle_wrap_btn = DOM.el(`#toggle_wrap`)

  if (toggle_wrap_btn) {
    DOM.ev(toggle_wrap_btn, `click`, () => {
      App.toggle_wrap()
    })
  }

  if (App.image_embed()) {
    App.msg_image = Msg.factory({
      id: `modal_image`,
      class: `modal_image`,
      enable_titlebar: true,
      window_x: `floating_right`,
      center_titlebar: true,
      disable_content_padding: true,
      after_show: () => {
        App.update_modal_image_title()
      },
      after_close: () => {
        App.reset_modal_image()

        if (App.corner_mode === `modal_image`) {
          App.close_corner_msg()
        }
      },
    })

    let t = DOM.el(`#template_image`)
    App.msg_image.set(t.innerHTML)
    App.clear_modal_image_title()
    let img = DOM.el(`#modal_image`)
    let touch_start_x = 0
    let touch_start_y = 0
    let touch_tracking = false
    let skip_next_click = false

    DOM.ev(img, `load`, () => {
      App.update_modal_image_title()
    })

    DOM.ev(img, `touchstart`, (e) => {
      if (App.image_expanded || (e.touches.length !== 1) || !App.can_expand_modal_image()) {
        touch_tracking = false
        return
      }

      let touch = e.touches[0]
      touch_start_x = touch.clientX
      touch_start_y = touch.clientY
      touch_tracking = true
    }, {passive: true})

    DOM.ev(img, `touchmove`, (e) => {
      if (!touch_tracking) {
        return
      }

      // Cancel tracking on multi-touch so pinch-zoom is never interrupted.
      if (e.touches.length !== 1) {
        touch_tracking = false
        return
      }

      let touch = e.touches[0]
      let dx = Math.abs(touch.clientX - touch_start_x)
      let dy = Math.abs(touch.clientY - touch_start_y)

      if ((dy >= 24) && (dy > dx)) {
        touch_tracking = false
        skip_next_click = true
        App.expand_modal_image()
      }
    }, {passive: true})

    DOM.ev(img, `touchend`, () => {
      touch_tracking = false

      if (skip_next_click) {
        setTimeout(() => {
          skip_next_click = false
        }, 300)
      }
    })

    DOM.ev(img, `touchcancel`, () => {
      touch_tracking = false
      skip_next_click = false
    })

    DOM.ev(img, `click`, () => {
      if (skip_next_click) {
        skip_next_click = false
        return
      }

      App.hide_modal_image()
    })

    DOM.ev(img, `wheel`, () => {
      App.expand_modal_image()
    })

    if (App.msg_image.topbar) {
      DOM.ev(App.msg_image.topbar, `click`, () => {
        if (App.modal_image_title_click) {
          App.modal_image_title_click()
        }
      })

      DOM.ev(App.msg_image.topbar, `wheel`, () => {
        App.expand_modal_image()
      })
    }
  }

  let video = App.get_video()

  if (video) {
    DOM.ev(video, `wheel`, (e) => {
      if (e.shiftKey) {
        if (e.deltaY < 0) {
          App.increase_media_size()
        }
        else {
          App.decrease_media_size()
        }

        e.preventDefault()
      }
    })
  }
}

// Periodically update the relative post age label locally without network requests.
App.setup_date = () => {
  let delay = 30

  setInterval(function() {
    App.update_date()
  }, 1000 * delay)

  App.update_date()
}

App.sanitize_markdown_fragment = (html) => {
  let doc = new DOMParser().parseFromString(html, `text/html`)

  let blocked_tags = new Set([
    `SCRIPT`, `IFRAME`, `OBJECT`, `EMBED`, `STYLE`, `LINK`,
    `META`, `BASE`, `FORM`, `SVG`, `MATH`, `TEMPLATE`,
  ])

  let url_attrs = new Set([`href`, `src`, `action`, `xlink:href`])
  let allowed_protocols = new Set([`http:`, `https:`, `mailto:`])

  for (let el of Array.from(doc.body.querySelectorAll(`*`))) {
    // SVG/MathML elements keep lowercase tagNames in HTML documents, so normalize
    if (blocked_tags.has(el.tagName.toUpperCase())) {
      el.remove()
      continue
    }

    for (let attr of Array.from(el.attributes)) {
      let name = attr.name.toLowerCase()

      if (name.startsWith(`on`) || (name === `style`) || (name === `srcdoc`) || (name === `formaction`)) {
        el.removeAttribute(attr.name)
        continue
      }

      if (url_attrs.has(name)) {
        let raw_val = attr.value.trim()

        if (raw_val.startsWith(`#`)) {
          continue
        }

        let safe = false

        try {
          let parsed = new URL(raw_val, window.location.origin)
          safe = allowed_protocols.has(parsed.protocol)
        }
        catch (err) {
          safe = false
        }

        if (!safe) {
          el.removeAttribute(attr.name)
        }
      }
    }

    if ((el.tagName === `A`) && el.hasAttribute(`href`)) {
      el.setAttribute(`rel`, `noopener noreferrer`)
    }
  }

  let frag = document.createDocumentFragment()

  while (doc.body.firstChild) {
    frag.appendChild(doc.body.firstChild)
  }

  return frag
}

App.start_markdown = async () => {
  await App.load_script(`/static/js/libs/marked.js`)

  // Ensure inline/raw HTML in markdown is escaped instead of rendered
  // so that fenced blocks like ```html don't execute as DOM
  try {
    if (window.marked) {
      if (marked.use) {
        marked.use({
          renderer: {
            html: (token) => {
              let html = typeof token === `string` ? token : token.text
              return App.safe_html(html)
            },
          },
        })
      }
      else if (marked.setOptions) {
        // Older marked versions: attempt to enable sanitization
        marked.setOptions({
          sanitize: true,
          sanitizer: (html) => App.safe_html(html),
        })
      }
    }
  }
  catch (e) {
    App.print_error(e)
  }

  let view = DOM.el(`#markdown`)
  let text = view.textContent.trim()
  App.original_markdown = text

  try {
    let html = marked.parse(
      text.replace(/[\u200B-\u200F\uFEFF]/g, ``).trim(),
    )

    view.textContent = ``
    view.appendChild(App.sanitize_markdown_fragment(html))
  }
  catch (e) {
    App.print_error(e)
  }
}

App.setup_scrollers = () => {
  let r_bottom = DOM.el(`#lobottomy`)

  if (r_bottom) {
    DOM.ev(r_bottom, `click`, () => {
      App.to_bottom(true)
    })
  }

  let r_top = DOM.el(`#totopia`)

  if (r_top) {
    DOM.ev(r_top, `click`, () => {
      App.to_top(true)
    })
  }
}

App.edit_privacy = async (privacy) => {
  if (privacy === App.post.privacy) {
    return
  }

  let ids = [App.post.id]
  let response = await App.post_json(`/edit_privacy`, {ids, privacy})

  if (!response) {
    return
  }

  if (response.redirected) {
    App.location(response.url)
    return
  }

  if (response.ok) {
    App.post.privacy = privacy
    App.update_privacy()
  }
  else {
    App.feedback(response)
  }
}

App.update_privacy = () => {
  let privacy = DOM.el(`#privacy`)
  privacy.textContent = App.capitalize(App.post.privacy)
  let url = new URL(window.location.href)

  // Mirror the server's private URL mark (only when mark_private_posts is enabled)
  if (App.private_mark) {
    if (App.post.privacy === `private`) {
      url.searchParams.set(App.private_mark, `true`)
    }
    else {
      url.searchParams.delete(App.private_mark)
    }
  }

  App.change_menu_icon(`edit_post_opts_privacy`, App.icon(App.post.privacy))
  window.history.replaceState({}, document.title, url.toString())
}

App.start_youtube = () => {
  let video_id = App.post.youtube_id
  let iframe = DOM.create(`iframe`, ``, `youtube`)
  iframe.src = `https://www.youtube.com/embed/${video_id}`
  iframe.title = `YouTube video player`
  iframe.allowFullscreen = true
  let container = DOM.el(`#youtube_container`)
  container.appendChild(iframe)
  DOM.show(container)
}

App.show_url = () => {
  let c = DOM.el(`#url_container`)
  let raw = (App.post.text || ``).trim()
  let href = App.safe_url(raw)
  c.textContent = ``

  if (href) {
    let a = DOM.create(`a`)
    a.href = href
    a.textContent = raw
    a.rel = `noopener noreferrer`
    c.appendChild(a)
  }
  else {
    c.textContent = raw
  }
}

App.format_description = () => {
  let more = DOM.el(`#description_more`)

  if (!App.post.description) {
    DOM.hide(`#description_container`)

    if (more) {
      DOM.hide(more)
    }

    return
  }

  let description = DOM.el(`#description`)
  let truncated = false

  if (description) {
    // text_html escapes < and > itself before adding any markup
    description.innerHTML = App.text_html(App.post.description)

    if (App.is_ascii_art(App.post.description)) {
      description.classList.add(`mono`)
    }
    else {
      description.classList.remove(`mono`)
    }

    let max_chars = App.max_description_preview || 0
    let max_lines = App.max_description_preview_lines || 0

    if (!App.description_expanded && ((max_chars > 0) || (max_lines > 0))) {
      truncated = App.truncate_element(description, max_chars, max_lines)
    }
  }

  if (more) {
    if (truncated) {
      DOM.show(more)
    }
    else {
      DOM.hide(more)
    }
  }

  DOM.show(`#description_container`)

  if (App.sync_cmd_links) {
    App.sync_cmd_links()
  }
}

App.expand_description = () => {
  App.description_expanded = true
  App.format_description()
}

App.truncate_element = (root, max_chars = 0, max_lines = 0) => {
  let count = 0
  let lines = 1
  let has_content = false
  let pending_block_break = false
  let truncated = false

  function walk(node) {
    let children = Array.from(node.childNodes)

    for (let child of children) {
      if (truncated) {
        child.remove()
        continue
      }

      if (child.nodeType === Node.TEXT_NODE) {
        if (pending_block_break && (child.nodeValue.trim().length > 0)) {
          pending_block_break = false
          lines += 1
        }

        let chars = Array.from(child.nodeValue)
        let cut_idx = -1
        let hit_char_limit = false
        let hit_line_limit = false

        for (let i = 0; i < chars.length; i++) {
          let ch = chars[i]

          if ((max_lines > 0) && (lines > max_lines)) {
            cut_idx = i
            hit_line_limit = true
            break
          }

          if (ch === `\n`) {
            if ((max_lines > 0) && (lines >= max_lines)) {
              cut_idx = i
              hit_line_limit = true
              break
            }

            lines += 1
          }

          if ((max_chars > 0) && (count >= max_chars)) {
            cut_idx = i
            hit_char_limit = true
            break
          }

          count += 1

          if (/\S/.test(ch)) {
            has_content = true
          }
        }

        if (cut_idx !== -1) {
          let rest = chars.slice(cut_idx).join(``)

          if (rest.trim().length > 0) {
            if (cut_idx > 0) {
              let cut = chars.slice(0, cut_idx).join(``)

              if (hit_char_limit) {
                let next_char = chars[cut_idx] || ``

                if (/\S/.test(next_char) && /\S$/.test(cut)) {
                  let last_space = cut.search(/\s\S*$/)

                  if ((last_space > 0) && ((cut.length - last_space) <= 20)) {
                    let snapped = cut.slice(0, last_space).trimEnd()

                    if (snapped.length > 0) {
                      cut = snapped
                    }
                  }
                }
              }

              child.nodeValue = cut.trimEnd()
            }
            else {
              child.remove()
            }

            truncated = true
          }
          else {
            child.nodeValue = chars.slice(0, cut_idx).join(``)

            if (hit_line_limit) {
              lines = max_lines + 1
            }
          }
        }
      }
      else if (child.nodeType === Node.ELEMENT_NODE) {
        if ((child.tagName === `IMG`) || (child.tagName === `HR`)) {
          if (pending_block_break) {
            pending_block_break = false
            lines += 1
          }

          if (((max_lines > 0) && (lines > max_lines)) || ((max_chars > 0) && (count >= max_chars))) {
            child.remove()
            truncated = true
          }
          else {
            count += 1
            has_content = true
          }
        }
        else if (child.tagName === `DIV`) {
          if (has_content || pending_block_break) {
            pending_block_break = false
            lines += 1
          }

          if (((max_lines > 0) && (lines > max_lines)) || ((max_chars > 0) && (count >= max_chars))) {
            child.remove()
            truncated = true
          }
          else {
            walk(child)

            if (truncated && !child.textContent && !child.querySelector(`img, hr`)) {
              child.remove()
            }
            else if (!truncated) {
              has_content = true
              pending_block_break = true
            }
          }
        }
        else {
          walk(child)

          if (truncated && !child.textContent && !child.querySelector(`img, hr`)) {
            child.remove()
          }
        }
      }
    }
  }

  walk(root)

  if (truncated) {
    while (root.lastChild && (root.lastChild.nodeType === Node.TEXT_NODE) && !root.lastChild.nodeValue.trim()) {
      root.lastChild.remove()
    }

    if (root.lastChild && (root.lastChild.nodeType === Node.TEXT_NODE)) {
      root.lastChild.nodeValue = `${root.lastChild.nodeValue.trimEnd()}...`
    }
    else {
      root.append(document.createTextNode(`...`))
    }
  }

  return truncated
}

App.wrapped = () => {
  return App.storage_value(`wrapped_editor`, true)
}

App.is_application = () => {
  if (App.post.mtype.startsWith(`application`)) {
    if (App.post.mtype.includes(`flash`)) {
      return true
    }
  }

  return false
}

App.scroll_modal_up = () => {
  let container = DOM.el(App.modal_image_container_id)

  if (container) {
    container.scrollTop -= App.modal_image_scroll_step
  }
}

App.scroll_modal_down = () => {
  let container = DOM.el(App.modal_image_container_id)

  if (container) {
    container.scrollTop += App.modal_image_scroll_step
  }
}

App.change_media_size = (what, size) => {
  function set_height(h) {
    el.style.height = h
    el.style.maxHeight = h
  }

  function set_width(w) {
    el.style.width = w
    el.style.maxWidth = w
  }

  if (App.max_on) {
    return
  }

  let el = DOM.el(`#image`) || App.get_video() || DOM.el(`#flash`)

  if (!el) {
    return
  }

  let width = el.clientWidth
  let height = el.clientHeight
  let ratio = height / width
  let prev_width = el.style.width
  let prev_height = el.style.height
  let prev_max_width = el.style.maxWidth
  let prev_max_height = el.style.maxHeight
  let new_width = what === `increase` ? width + size : width - size
  let new_height = new_width * ratio

  if (what === `decrease`) {
    if ((new_width < 200) || (new_height < 200)) {
      return
    }
  }

  // Capture initial inline styles once so empty defaults aren't overwritten
  if (!App.original_media_size) {
    App.original_media_size = {
      width: prev_width,
      height: prev_height,
      max_width: prev_max_width,
      max_height: prev_max_height,
    }
  }

  set_width(`${new_width}px`)
  set_height(`${new_height}px`)

  if (what === `increase`) {
    let actual_width = el.clientWidth
    let actual_height = el.clientHeight
    let actual_ratio = actual_height / actual_width

    if (Math.abs(actual_ratio - ratio) > 0.05) {
      el.style.width = prev_width
      el.style.height = prev_height
      el.style.maxWidth = prev_max_width
      el.style.maxHeight = prev_max_height
    }
  }
}

App.increase_media_size = () => {
  App.change_media_size(`increase`, 50)
}

App.decrease_media_size = () => {
  App.change_media_size(`decrease`, 50)
}

App.reset_media_size = () => {
  if (App.max_on) {
    App.reset_max()
  }

  let el = DOM.el(`#image`) || App.get_video() || DOM.el(`#flash`)

  if (!el || !App.original_media_size) {
    return
  }

  el.style.width = App.original_media_size.width
  el.style.height = App.original_media_size.height
  el.style.maxWidth = App.original_media_size.max_width
  el.style.maxHeight = App.original_media_size.max_height
}

App.check_max_editor = () => {
  // The Ace editor loads asynchronously and may not exist yet
  if (!App.editor) {
    return
  }

  let mheight = parseInt(App.get_css_var(`max_height`))

  if (App.max_on) {
    if (App.get_max_type() === `editor`) {
      let line_height = App.editor.renderer.line_height || 16
      let max_lines = Math.floor(mheight / line_height) - 2

      App.editor.setOptions({
        maxLines: max_lines > 1 ? max_lines : Infinity,
      })

      App.editor.resize()
    }
  }
  else if (App.get_max_type() === `editor`) {
    App.editor.setOptions({
      maxLines: App.editor_lines,
    })

    App.editor.resize()
  }
}

App.set_volume = (vol) => {
  let video = DOM.el(`video`)

  if (!video) {
    return
  }

  video.muted = false
  vol = App.clamp(vol, 1, 0)
  video.volume = vol
  App.show_volume_feedback()
}

App.show_volume_feedback = () => {
  let video = DOM.el(`video`)

  if (!video) {
    return
  }

  let vol = video.volume
  let feedback = DOM.el(`#volume_feedback`)

  if (feedback) {
    let text = `${Math.round(vol * 100)}%`
    App.set_volume_feedback(text)
  }
}

App.set_volume_feedback = (text) => {
  clearTimeout(App.volume_timeout)
  let feedback = DOM.el(`#volume_feedback`)
  feedback.textContent = text
  DOM.show(feedback)

  App.volume_timeout = setTimeout(() => {
    DOM.hide(feedback)
  }, App.SECOND * 1.6)
}

App.volume_up = (step = 0.05) => {
  let video = DOM.el(`video`)

  if (!video) {
    return
  }

  App.set_volume(video.volume + step)
}

App.volume_down = (step = 0.05) => {
  let video = DOM.el(`video`)

  if (!video) {
    return
  }

  App.set_volume(video.volume - step)
}

App.toggle_volume = () => {
  let video = DOM.el(`video`)

  if (!video) {
    return
  }

  video.muted = !video.muted

  if (video.muted) {
    App.set_volume_feedback(`(M)`)
  }
  else {
    App.show_volume_feedback()
  }
}

App.show_volume = () => {
  App.setup_volume_opts(true)
}

App.set_play_text = (text) => {
  let el = DOM.el(`#play`)

  if (el) {
    el.textContent = text
  }
}

App.toggle_play = () => {
  let video = DOM.el(`video`)

  if (!video) {
    return
  }

  if (video.paused) {
    App.play_video(video)
  }
  else {
    video.pause()
  }
}

App.setup_video = () => {
  let video = App.get_video()

  if (!video) {
    return
  }

  DOM.ev(video, `click`, () => App.init_audio_context(), {once: true})

  DOM.ev(video, `play`, () => {
    if (App.playback_rate_mode) {
      App.set_video_preserve_pitch(App.playback_rate_mode !== `pitch`)
    }

    App.apply_pending_video_time()
    App.setup_audio_context(video)
  })

  DOM.ev(video, `playing`, () => {
    App.set_play_text(`Pause`)
    App.apply_pending_video_time()

    if (App.audio_context || App.has_audio_effects()) {
      App.setup_audio_context(video)
    }

    if (App.video_jump_enabled) {
      App.video_jump_action()
    }
  })

  DOM.ev(video, `pause`, () => {
    App.set_play_text(`Play`)
  })

  DOM.ev(video, `loadedmetadata`, () => {
    App.apply_pending_video_time()
  })

  DOM.ev(video, `loadeddata`, () => {
    App.apply_pending_video_time()

    if (typeof App.current_pitch_step !== `undefined`) {
      App.current_pitch_step = 0
    }
  })
}

App.reset_max = () => {
  if (App.max_on && App.get_max_type()) {
    App.toggle_max(false)
  }
}

App.get_file_path = () => {
  let file_btn = DOM.el(`#file_button`)
  return file_btn.dataset.href
}

App.download_file = (new_tab = false, force = false) => {
  function action() {
    let url = App.get_file_path()
    App.goto_url(url, new_tab)
  }

  if (force) {
    action()
    return
  }

  let confirm_args = {
    message: `Download file`,
    callback_yes: () => {
      action()
    },
  }

  App.confirmbox(confirm_args)
}

App.expand_title = () => {
  let title = DOM.el(`#title`)
  title.classList.add(`expanded`)
  title.title = ``
}

App.collapse_title = () => {
  let title = DOM.el(`#title`)
  title.classList.remove(`expanded`)
  title.title = App.get_title()
}

App.create_title_debouncer = () => {
  let title = DOM.el(`#title`)

  App.title_debouncer = App.create_debouncer(() => {
    App.collapse_title()
  }, App.SECOND * 2)

  DOM.ev(title, `mouseleave`, () => {
    App.title_debouncer.call()
  })

  DOM.ev(title, `mouseenter`, () => {
    App.title_debouncer.cancel()
  })
}

App.get_title = () => {
  return App.post.title || App.post.original
}

App.list_zip = async () => {
  let url = App.get_file_path()

  zip.configure({
    useWebWorkers: false,
  })

  let zip_file

  try {
    let reader

    if (zip.HttpReader) {
      reader = new zip.HttpReader(url, {
        useRangeHeader: true,
      })
    }
    else {
      let response = await App.fetch(url)
      let blob = await response.blob()
      reader = new zip.BlobReader(blob)
    }

    zip_file = new zip.ZipReader(reader)
    let entries = await zip_file.getEntries()

    let file_list = entries.map(entry => {
      let size_str = entry.directory ? `(Dir)` : `(${App.size_string(entry.uncompressedSize)})`
      let div = DOM.create(`div`)
      div.classList.add(`zip_item`)
      div.textContent = `${entry.filename} ${size_str}`
      return div
    })

    file_list.sort((a, b) => a.textContent.localeCompare(b.textContent))
    let container = DOM.create(`div`)

    for (let item of file_list) {
      container.append(item)
    }

    App.msgbox(container, `html`)
  }
  catch (err) {
    App.print_error(err)
    App.popmsg(`Couldn't list ZIP contents`)
  }
  finally {
    if (zip_file) {
      await zip_file.close()
    }
  }
}

App.show_zip_file_menu = () => {
  App.setup_zip_file_opts(true)
}

App.get_video = () => {
  return DOM.el(`#video`)
}

App.video_percentage = (n) => {
  if ((n < 1) || (n > 9)) {
    return
  }

  let video = App.get_video()

  if (!video) {
    return
  }

  if (!video.duration || isNaN(video.duration)) {
    return
  }

  let p = n * 0.1
  let time = video.duration * p
  video.currentTime = time
}

App.handle_cast = () => {
  let el = DOM.el(`#video`)

  if (el && el.remote && (el.remote.state === `disconnected`)) {
    el.remote.prompt()
  }
}