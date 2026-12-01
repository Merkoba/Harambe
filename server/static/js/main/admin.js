App.init = () => {
  App.selected_items = []
  App.last_checkbox = null
  App.sample_name = ``
  App.sample_cache = {}
  App.sample_req_id = 0
  App.inbox_read_inflight = new Set()
  App.key_events()
  App.pointer_events()
  let refresh_btn = DOM.el(`#refresh`)

  if (refresh_btn) {
    DOM.ev(refresh_btn, `click`, () => {
      App.refresh()
    })

    DOM.ev(refresh_btn, `middle_click`, (e) => {
      App.refresh(true)
    })
  }

  let random_btn = DOM.el(`#random`)

  if (random_btn) {
    DOM.ev(random_btn, `click`, () => {
      App.random_page()
    })

    DOM.ev(random_btn, `middle_click`, (e) => {
      App.do_random_page()
    })
  }

  let del_sel = DOM.el(`#delete_selected`)

  if (del_sel) {
    App.setup_delete_button(del_sel)
  }

  App.setup_edit()
  let page_select = DOM.el(`#page_select`)

  if (page_select) {
    App.fill_page_select(page_select)

    DOM.ev(page_select, `change`, () => {
      App.on_page_select_change()
    })
  }

  let media_select = DOM.el(`#media_select`)

  if (media_select) {
    App.set_active_media_select()

    DOM.ev(media_select, `change`, () => {
      App.on_media_select_change(media_select)
    })
  }

  let status_select = DOM.el(`#status_select`)

  if (status_select) {
    status_select.value = App.inbox_status || `all`

    DOM.ev(status_select, `change`, () => {
      App.do_search()
    })
  }

  let mark_read_btn = DOM.el(`#mark_read`)

  if (mark_read_btn) {
    DOM.ev(mark_read_btn, `click`, () => {
      App.mark_selected_messages(true)
    })
  }

  let mark_unread_btn = DOM.el(`#mark_unread`)

  if (mark_unread_btn) {
    DOM.ev(mark_unread_btn, `click`, () => {
      App.mark_selected_messages(false)
    })
  }

  let filter = DOM.el(`#filter`)

  if (filter) {
    DOM.ev(filter, `input`, () => {
      App.do_filter()
    })

    if (!App.is_touch()) {
      filter.focus()
    }
  }

  let cb = DOM.el(`#checkbox`)

  if (cb) {
    DOM.ev(cb, `click`, () => {
      App.toggle_select()
    })
  }

  let add = DOM.el(`#add`)

  if (add) {
    DOM.ev(add, `click`, () => {
      App.location(`/edit_user`)
    })
  }

  App.setup_pages()
  let menu_opts = DOM.el(`#template_menu_opts`)

  if (menu_opts) {
    App.setup_menu_opts()
    let menu = DOM.el(`#menu`)

    if (menu) {
      DOM.evs(menu, [`click`, `middle_click`], () => {
        App.show_menu()
      })
    }
  }

  let user_opts = DOM.el(`#template_user_opts`)

  if (user_opts) {
    App.setup_user_opts()
  }

  for (let el of DOM.els(`.reaction_value`)) {
    let v = el.innerText
    let item = el.closest(`.item`)
    let raw_post = (item && item.dataset.post) || ``
    let post_name = raw_post !== `?` ? raw_post : ``
    el.innerHTML = App.text_html(v, false, {post_name})
  }

  App.setup_sample()
}

App.goto_page = (page, new_tab = false) => {
  let psize = App.page_size
  let url = new URL(window.location.href)
  url.searchParams.set(`page`, page)
  url.searchParams.set(`page_size`, psize)

  if (App.used_user_id) {
    url.searchParams.set(`user_id`, App.used_user_id)
  }

  App.goto_url(url.href, new_tab)
}

App.fill_page_select = (page_select) => {
  function add_option(n, selected = false) {
    let option = document.createElement(`option`)
    option.value = n
    option.innerText = n
    option.selected = selected
    page_select.appendChild(option)
  }

  function add_separator() {
    let sep = document.createElement(`hr`)
    page_select.appendChild(sep)
  }

  add_option(`Default`, App.def_page_size)
  add_separator()
  let max_psize = parseInt(App.max_page_size) || 0
  let nums = [5, 10, 20, 50, 100, 250]

  if (max_psize > 0) {
    nums = nums.filter(n => n <= max_psize)

    if (!nums.includes(max_psize)) {
      nums.push(max_psize)
    }
  }

  for (let n of nums) {
    let selected = false

    if (!App.def_page_size) {
      if (App.page_size === n.toString()) {
        selected = true
      }
    }

    add_option(n, selected)
  }
}

App.on_page_select_change = () => {
  App.do_search()
}

// Bind Delete button: click deletes selected, middle-click (or long-press on mobile) deletes all.
App.setup_delete_button = (del_sel) => {
  let lp_timer = null
  let lp_start_x = 0
  let lp_start_y = 0
  let lp_suppress_click = false
  let lp_fired_until = 0
  let lp_delay = 650
  let lp_move_limit = 12

  function clear_longpress() {
    if (lp_timer) {
      clearTimeout(lp_timer)
      lp_timer = null
    }
  }

  DOM.ev(del_sel, `click`, () => {
    if (lp_suppress_click || (Date.now() < lp_fired_until)) {
      lp_suppress_click = false
      lp_fired_until = 0
      return
    }

    App.delete_selected()
  })

  DOM.ev(del_sel, `middle_click`, () => {
    App.delete_all()
  })

  DOM.ev(del_sel, `touchstart`, (e) => {
    lp_suppress_click = false
    lp_fired_until = 0

    if (!App.is_touch() && !App.is_mobile()) {
      return
    }

    clear_longpress()

    if (!e.touches || (e.touches.length !== 1)) {
      return
    }

    lp_start_x = e.touches[0].clientX
    lp_start_y = e.touches[0].clientY

    lp_timer = setTimeout(() => {
      lp_timer = null
      lp_suppress_click = true
      App.delete_all()
    }, lp_delay)
  }, {passive: true})

  DOM.ev(del_sel, `touchmove`, (e) => {
    if (!lp_timer || !e.touches || (e.touches.length !== 1)) {
      clear_longpress()
      return
    }

    let dx = e.touches[0].clientX - lp_start_x
    let dy = e.touches[0].clientY - lp_start_y

    if ((Math.abs(dx) > lp_move_limit) || (Math.abs(dy) > lp_move_limit)) {
      clear_longpress()
    }
  }, {passive: true})

  DOM.ev(del_sel, `touchend`, () => {
    clear_longpress()

    if (lp_suppress_click) {
      lp_fired_until = Date.now() + 500
    }
  }, {passive: true})

  DOM.ev(del_sel, `touchcancel`, () => {
    clear_longpress()
    lp_suppress_click = false
    lp_fired_until = 0
  }, {passive: true})

  DOM.ev(del_sel, `contextmenu`, (e) => {
    if (App.is_touch() || App.is_mobile()) {
      e.preventDefault()
    }
  })
}

// Return checkboxes belonging to currently visible (non-filtered-out) rows.
App.visible_checkboxes = () => {
  return DOM.els(`.select_checkbox`).filter((cb) => {
    let item = cb.closest(`.item`)
    return item && !DOM.is_hidden(item)
  })
}

// Keep the header Select All checkbox in sync with visible row checkboxes.
App.sync_select_all_checkbox = () => {
  let header_cb = DOM.el(`#checkbox`)

  if (!header_cb) {
    return
  }

  let boxes = App.visible_checkboxes()
  header_cb.checked = (boxes.length > 0) && boxes.every(cb => cb.checked)
}

// Handle redirects (e.g. expired admin session) and errors on admin action requests.
App.handle_action_response = (response) => {
  if (response.redirected) {
    App.location(response.url)
    return false
  }

  if (!response.ok) {
    App.feedback(response)
    return false
  }

  return true
}

// Reset stale selection/range state and render empty notice if all rows were removed.
App.after_delete_items = () => {
  App.selected_items = []

  if (App.last_checkbox && !App.last_checkbox.isConnected) {
    App.last_checkbox = null
  }

  App.sync_select_all_checkbox()

  if (App.get_items().length === 0) {
    let table = DOM.el(`.table`, `#items`)

    if (table) {
      let empty = DOM.create(`div`, `no_items_found`)
      empty.textContent = App.mode === `inbox` ? `No messages found` : `No items found`
      table.replaceWith(empty)
    }
  }
}

App.delete_posts = () => {
  if (App.selected_items.length === 0) {
    App.popmsg(`No items selected`)
    return
  }

  let size = 0

  for (let post of App.selected_items) {
    size += parseFloat(post.dataset.size) || 0
  }

  size = Math.round(size * 100) / 100
  let s = App.singplural(`post`, App.selected_items.length)

  let confirm_args = {
    message: `Delete ${App.selected_items.length} ${s} (${App.size_string(size)})`,
    callback_yes: () => {
      let posts = []

      for (let post of App.selected_items) {
        posts.push(parseInt(post.dataset.post_id, 10))
      }

      App.delete_selected_posts(posts)
    },
  }

  App.confirmbox(confirm_args)
}

App.delete_selected_posts = async (ids) => {
  let response = await fetch(`/delete_posts`, {
    method: `POST`,
    headers: {
      "Content-Type": `application/json`,
    },
    body: JSON.stringify({ids}),
  })

  if (App.handle_action_response(response)) {
    App.remove_posts(ids)
  }
}

App.remove_posts = (posts) => {
  for (let post of posts) {
    let el = DOM.el(`.item[data-post_id="${post}"]`)

    if (el) {
      let name = el.dataset.post

      if (name) {
        delete App.sample_cache[name]

        if (App.sample_name === name) {
          App.close_sample()
        }
      }

      el.remove()
    }
  }

  App.after_delete_items()
}

App.delete_all_posts = async () => {
  let response = await fetch(`/delete_all_posts`, {
    method: `POST`,
    headers: {
      "Content-Type": `application/json`,
    },
    body: JSON.stringify({}),
  })

  if (App.handle_action_response(response)) {
    App.location(`/admin/posts`)
  }
}

App.select_all = () => {
  let checkboxes = App.visible_checkboxes()

  for (let checkbox of checkboxes) {
    checkbox.checked = true
  }

  App.sync_select_all_checkbox()
}

App.unselect_all = () => {
  let checkboxes = App.visible_checkboxes()

  for (let checkbox of checkboxes) {
    checkbox.checked = false
  }

  App.sync_select_all_checkbox()
}

App.size_string = (size) => {
  size /= 1000

  if (size < 1000) {
    return `${size.toFixed(2)} kb`
  }

  size /= 1000

  if (size < 1000) {
    return `${size.toFixed(2)} mb`
  }

  size /= 1000
  return `${size.toFixed(2)} gb`
}

App.do_search = (query = ``, use_media_type = true, new_tab = false) => {
  if (!query) {
    query = DOM.el(`#filter`).value.trim()
  }

  let url = new URL(window.location.href)
  let media_type

  if (query.startsWith(`media_type::`)) {
    media_type = query.split(`media_type::`).at(-1).trim()
    query = ``
  }

  if (use_media_type || media_type) {
    media_type = media_type || App.get_media_type()

    if (media_type) {
      url.searchParams.set(`media_type`, media_type)
    }
  }
  else {
    url.searchParams.delete(`media_type`)
  }

  let page_size = App.get_page_size()

  if (page_size) {
    url.searchParams.set(`page_size`, page_size)
  }

  let status_select = DOM.el(`#status_select`)

  if (status_select) {
    url.searchParams.set(`status`, status_select.value)
  }

  url.searchParams.delete(`page`)
  url.searchParams.set(`query`, App.encode_uri(query))
  App.goto_url(url.href, new_tab)
}

App.edit_post_title = (el) => {
  let items = App.get_selected()

  if (items.length === 0) {
    App.popmsg(`No items selected`)
    return
  }

  let ids = items.map(x => parseInt(x.dataset.post_id, 10))
  App.msg_post_edit.close()

  let prompt_args = {
    placeholder: `Enter new title`,
    max: App.max_title_length,
    callback: async (title) => {
      let response = await fetch(`/edit_title`, {
        method: `POST`,
        headers: {
          "Content-Type": `application/json`,
        },
        body: JSON.stringify({ids, title}),
      })

      if (App.handle_action_response(response)) {
        let json = await App.json(response)
        let new_title = json.title || title.trim()

        for (let item of items) {
          item.dataset.title = new_title
          let link = DOM.el(`.post_name`, item)

          if (link) {
            link.textContent = new_title
            link.title = new_title
          }
        }
      }
    },
  }

  App.prompt_text(prompt_args)
}

App.edit_post_privacy = (privacy) => {
  let items = App.get_selected()

  if (items.length === 0) {
    App.popmsg(`No items selected`)
    return
  }

  let ids = items.map(x => parseInt(x.dataset.post_id, 10))
  App.msg_post_edit.close()
  let message = `Make selected posts ${privacy}`

  let confirm_args = {
    message,
    callback_yes: async () => {
      let response = await fetch(`/edit_privacy`, {
        method: `POST`,
        headers: {
          "Content-Type": `application/json`,
        },
        body: JSON.stringify({ids, privacy}),
      })

      if (App.handle_action_response(response)) {
        let priv_label = privacy === `public` ? `Public` : `Private`

        for (let item of items) {
          let prev_priv = item.dataset.privacy || ``
          let is_lister = !prev_priv.includes(`Not Lister`) && prev_priv.includes(`Lister`)
          let lister_str = is_lister ? `Lister` : `Not Lister`
          let privacy_str = `${priv_label} | ${lister_str}`
          let listed_str = (privacy === `public`) && is_lister ? `Yes` : `No`
          item.dataset.privacy = privacy_str
          item.dataset.listed = listed_str
          let cell = DOM.el(`.listed_cell`, item)

          if (cell) {
            cell.textContent = listed_str
            cell.title = privacy_str
          }
        }
      }
    },
  }

  App.confirmbox(confirm_args)
}

App.toggle_select = () => {
  let checkboxes = App.visible_checkboxes()

  for (let checkbox of checkboxes) {
    if (!checkbox.checked) {
      App.select_all()
      return
    }
  }

  App.unselect_all()
}

App.get_selected = () => {
  let items = []
  let checkboxes = App.visible_checkboxes()

  for (let checkbox of checkboxes) {
    if (checkbox.checked) {
      items.push(checkbox.closest(`.item`))
    }
  }

  return items
}

App.delete_selected = () => {
  let items = App.get_selected()

  if (items.length === 0) {
    App.popmsg(`No items selected`)
    return
  }

  App.selected_items = items

  if (App.mode === `admin_users`) {
    App.delete_users()
  }
  else if (App.mode === `admin_posts`) {
    App.delete_posts()
  }
  else if (App.mode === `admin_reactions`) {
    App.delete_reactions()
  }
  else if (App.mode === `inbox`) {
    App.delete_messages()
  }
}

App.delete_users = () => {
  if (App.selected_items.length === 0) {
    App.popmsg(`No items selected`)
    return
  }

  let total_posts = 0

  for (let user of App.selected_items) {
    total_posts += parseInt(user.dataset.num_posts, 10) || 0
  }

  let s = App.singplural(`user`, App.selected_items.length)
  let message = `Delete ${App.selected_items.length} ${s}`

  if (total_posts > 0) {
    let ps = App.singplural(`post`, total_posts)
    message += ` and ${total_posts} ${ps}`
  }

  let confirm_args = {
    message,
    callback_yes: () => {
      let users = []

      for (let user of App.selected_items) {
        users.push(parseInt(user.dataset.user_id, 10))
      }

      App.delete_selected_users(users)
    },
  }

  App.confirmbox(confirm_args)
}

App.delete_selected_users = async (ids) => {
  let response = await fetch(`/delete_users`, {
    method: `POST`,
    headers: {
      "Content-Type": `application/json`,
    },
    body: JSON.stringify({ids}),
  })

  if (App.handle_action_response(response)) {
    App.remove_users(ids)
  }
}

App.remove_users = (ids) => {
  for (let id of ids) {
    let el = DOM.el(`.item[data-user_id="${id}"]`)

    if (el) {
      el.remove()
    }
  }

  App.after_delete_items()
}

App.delete_normal_users = async () => {
  let response = await fetch(`/delete_normal_users`, {
    method: `POST`,
    headers: {
      "Content-Type": `application/json`,
    },
    body: JSON.stringify({}),
  })

  if (App.handle_action_response(response)) {
    App.location(`/admin/users`)
  }
}

App.sort_action = (what, desc = false, page = false) => {
  if (page) {
    let container = DOM.el(`#items_container`)
    let items = App.get_items()
    let date_fields = [`date`, `register_date`, `last_date`]
    let numeric_fields = [`rpm`, `max_size`, `size`, `views`, `num_posts`, `num_reactions`, `read`]
    let is_date = date_fields.includes(what)
    let is_numeric = is_date || numeric_fields.includes(what)

    // Invert date Asc/Desc to match server-side convention (Asc = newest first, Desc = oldest first)
    let effective_desc = is_date ? !desc : desc

    let data_key = is_date ? `${what}_ts` : what

    if (what === `media_type`) {
      data_key = `media_type_str`
    }

    items.sort((a, b) => {
      let value_a = a.dataset[data_key]
      let value_b = b.dataset[data_key]

      if (is_numeric) {
        let num_a = Number(value_a)
        let num_b = Number(value_b)

        if (!isNaN(num_a) && !isNaN(num_b)) {
          return effective_desc ? num_b - num_a : num_a - num_b
        }
      }

      let str_a = (value_a ?? ``).toString().toLowerCase()
      let str_b = (value_b ?? ``).toString().toLowerCase()
      return effective_desc ? str_b.localeCompare(str_a) : str_a.localeCompare(str_b)
    })

    container.innerHTML = ``

    for (let item of items) {
      container.appendChild(item)
    }
  }
  else {
    let sort_param = desc ? `${what}_desc` : `${what}_asc`
    let url = new URL(window.location.href)
    url.searchParams.set(`sort`, sort_param)
    url.searchParams.delete(`page`)
    url.searchParams.delete(`random`)
    App.location(url.href)
  }
}

App.do_sort = (what) => {
  App.sort_what = what
  App.setup_sort_opts(true)
}

// Format a human-readable field/action label for user edit confirmation dialogs.
App.mod_user_label = (what, value, vtype) => {
  let labels = {
    rpm: `RPM`,
    max_size: `Max Size`,
    apiuser: `API`,
    otp: `OTP`,
  }

  let label = labels[what] || App.capitalize(what)

  if (what === `otp`) {
    return `Disable OTP`
  }

  if (vtype === `bool`) {
    return `${label}: ${value ? `Yes` : `No`}`
  }

  if ((what === `mark`) && !value) {
    return `Clear Mark`
  }

  if (((what === `rpm`) || (what === `max_size`)) && (parseInt(value, 10) <= 0)) {
    return `Reset ${label}`
  }

  return label
}

App.mod_user = (what, value, vtype) => {
  let items = App.get_selected()

  if (!items.length) {
    return
  }

  if (what === `admin`) {
    items = items.filter(x => parseInt(x.dataset.user_id, 10) !== App.user_id)

    if (!items.length) {
      App.popmsg(`You can't change your own admin status`)
      return
    }
  }
  else if (what === `otp`) {
    items = items.filter(x => x.dataset.otp === `Yes`)

    if (!items.length) {
      App.popmsg(`No selected users have OTP enabled`)
      return
    }
  }
  else if (((what === `username`) || (what === `password`)) && (items.length > 1)) {
    App.popmsg(`Only one user can be changed at a time`)
    return
  }

  let s = App.singplural(`user`, items.length)
  let w = App.mod_user_label(what, value, vtype)

  let confirm_args = {
    message: `Modify ${items.length} ${s} (${w})`,
    callback_yes: () => {
      if (App.msg_user_edit) {
        App.msg_user_edit.close()
      }

      App.do_mod_user(items, what, value, vtype)
    },
  }

  App.confirmbox(confirm_args)
}

App.update_mod_user_ui = (items, what, value) => {
  if (((what === `rpm`) || (what === `max_size`)) && (parseInt(value, 10) <= 0)) {
    App.reload()
    return
  }

  let bool_fields = [`admin`, `poster`, `reacter`, `lister`, `reader`, `mage`, `apiuser`, `otp`]

  for (let item of items) {
    let is_self = parseInt(item.dataset.user_id, 10) === App.user_id

    if ((what === `admin`) && is_self) {
      continue
    }

    if (bool_fields.includes(what)) {
      let str = value ? `Yes` : `No`
      item.dataset[what] = str
      let cell = DOM.el(`.user_${what}_cell`, item)

      if (cell) {
        cell.textContent = str
      }

      if ((what === `otp`) && is_self) {
        App.otp_enabled = Boolean(value)
      }
    }
    else if ((what === `rpm`) || (what === `max_size`)) {
      let num = Math.min(9_000_000, parseInt(value, 10))
      let num_str = String(num)
      item.dataset[what] = num_str
      let cell = DOM.el(`.user_${what}_cell`, item)

      if (cell) {
        cell.textContent = num_str
      }
    }
    else if (what === `name`) {
      let raw_name = String(value).replace(/\s+/g, ` `).trim()
      item.dataset.name = raw_name
      let cell = DOM.el(`.user_name_cell`, item)

      if (cell) {
        let display_name = raw_name || `-`
        cell.textContent = display_name
        cell.title = display_name
      }

      if (is_self) {
        App.user_name = raw_name

        if (App.update_you_title) {
          App.update_you_title()
        }
      }
    }
    else if (what === `username`) {
      let uname = String(value).trim()
      item.dataset.username = uname
      let cell = DOM.el(`.user_username_cell`, item)

      if (cell) {
        let mark = item.dataset.mark || ``
        cell.title = mark ? `${uname} | ${mark}` : uname
        let btn = DOM.el(`.admin_user`, cell)

        if (btn) {
          btn.textContent = uname
        }
      }

      if (is_self) {
        App.username = uname

        if (App.update_you_title) {
          App.update_you_title()
        }
      }
    }
    else if (what === `mark`) {
      let mark = String(value).trim()
      item.dataset.mark = mark
      let cell = DOM.el(`.user_username_cell`, item)

      if (cell) {
        let uname = item.dataset.username || ``
        cell.title = mark ? `${uname} | ${mark}` : uname
      }
    }
  }
}

App.do_mod_user = async (items, what, value, vtype) => {
  let ids = items.map(x => parseInt(x.dataset.user_id, 10))

  let response = await fetch(`/mod_user`, {
    method: `POST`,
    headers: {
      "Content-Type": `application/json`,
    },
    body: JSON.stringify({ids, what, value, vtype}),
  })

  if (App.handle_action_response(response)) {
    App.update_mod_user_ui(items, what, value)
  }
}

App.delete_all = () => {
  if (App.mode === `admin_users`) {
    App.delete_all_items(`non-admin users`, () => {
      App.delete_normal_users()
    })
  }
  else if (App.mode === `admin_posts`) {
    App.delete_all_items(`posts`, () => {
      App.delete_all_posts()
    })
  }
  else if (App.mode === `admin_reactions`) {
    App.delete_all_items(`reactions`, () => {
      App.delete_all_reactions()
    })
  }
  else if (App.mode === `inbox`) {
    App.delete_all_items(`messages`, () => {
      App.delete_all_messages()
    })
  }
}

App.get_items = () => {
  return DOM.els(`.item`, DOM.el(`#items`))
}

App.filter_value = () => {
  let filter = DOM.el(`#filter`)
  return filter.value.trim()
}

App.do_filter = () => {
  function clean(s) {
    s = s.toLowerCase()
    return s.replace(/[\s:]/g, ``).trim()
  }

  let items = App.get_items()
  let value = clean(App.filter_value().toLowerCase())

  for (let item of items) {
    let post = item.dataset.post
    let ago = item.dataset.ago
    let date = item.dataset.date
    let size = item.dataset.size_str
    let title = item.dataset.title
    let original = item.dataset.original
    let uploader = item.dataset.uploader
    let views = item.dataset.views
    let listed = item.dataset.listed
    let mtype = item.dataset.mtype
    let uname = item.dataset.uname
    let name = item.dataset.name
    let ext = item.dataset.ext
    let username = item.dataset.username
    let rpm = item.dataset.rpm
    let max_size = item.dataset.max_size
    let mark = item.dataset.mark
    let reg_date = item.dataset.reg_date
    let last_date = item.dataset.last_date
    let admin = item.dataset.admin
    let lister = item.dataset.lister
    let reader = item.dataset.reader
    let mage = item.dataset.mage
    let apiuser = item.dataset.apiuser
    let otp = item.dataset.otp
    let value_ = item.dataset.value
    let num_posts = item.dataset.num_posts
    let num_reactions = item.dataset.num_reactions
    let full = item.dataset.full
    let privacy = item.dataset.privacy
    let regdate_ago = item.dataset.regdate_ago
    let lastdate_ago = item.dataset.lastdate_ago
    let description = item.dataset.description
    let subject = item.dataset.subject
    let contact = item.dataset.contact
    let sender = item.dataset.sender
    let body = item.dataset.body
    let read_str = item.dataset.read_str
    let ip = item.dataset.ip

    let opts = [
      post, ago, date, size, title, original, uploader, views, mage, apiuser, otp,
      listed, mtype, uname, name, ext, username, rpm, max_size, mark, full, lister,
      reg_date, last_date, admin, reader, value_, num_posts, num_reactions,
      privacy, regdate_ago, lastdate_ago, description,
      subject, contact, sender, body, read_str, ip,
    ]

    opts = opts.filter(x => x)
    opts = opts.map(x => clean(x))

    if (opts.some(x => x.includes(value))) {
      DOM.show(item)
    }
    else {
      DOM.hide(item)
    }
  }

  App.sync_select_all_checkbox()
}

App.mode_string = () => {
  let split = App.mode.split(`_`)
  return split.join(`/`)
}

App.delete_reactions = () => {
  if (App.selected_items.length === 0) {
    App.popmsg(`No items selected`)
    return
  }

  let s = App.singplural(`reaction`, App.selected_items.length)

  let confirm_args = {
    message: `Delete ${App.selected_items.length} ${s}`,
    callback_yes: () => {
      let reactions = []

      for (let reaction of App.selected_items) {
        reactions.push(parseInt(reaction.dataset.id, 10))
      }

      App.delete_selected_reactions(reactions)
    },
  }

  App.confirmbox(confirm_args)
}

App.delete_selected_reactions = async (ids) => {
  let response = await fetch(`/delete_reactions`, {
    method: `POST`,
    headers: {
      "Content-Type": `application/json`,
    },
    body: JSON.stringify({ids}),
  })

  if (App.handle_action_response(response)) {
    App.remove_reactions(ids)
  }
}

App.remove_reactions = (reactions) => {
  for (let id of reactions) {
    let el = DOM.el(`.item[data-id="${id}"]`)

    if (el) {
      el.remove()
    }
  }

  App.after_delete_items()
}

App.delete_all_reactions = async () => {
  let response = await fetch(`/delete_all_reactions`, {
    method: `POST`,
    headers: {
      "Content-Type": `application/json`,
    },
    body: JSON.stringify({}),
  })

  if (App.handle_action_response(response)) {
    App.location(`/admin/reactions`)
  }
}

App.show_menu = () => {
  App.msg_show(`menu`)
}

App.filter_focused = () => {
  let filter = DOM.el(`#filter`)
  return filter && (document.activeElement === filter)
}

App.on_checkbox_click = (e) => {
  let boxes = App.visible_checkboxes()

  if (e.shiftKey && App.last_checkbox && boxes.includes(App.last_checkbox)) {
    let checked = App.last_checkbox.checked
    let selected = [e.target]
    let waypoints = 0

    for (let box of boxes) {
      if (box === e.target) {
        waypoints += 1

        if (waypoints >= 2) {
          break
        }
      }
      else if (box === App.last_checkbox) {
        waypoints += 1

        if (waypoints >= 2) {
          break
        }
      }
      else if (waypoints === 1) {
        selected.push(box)
      }
    }

    for (let box of selected) {
      box.checked = checked
    }
  }

  App.last_checkbox = e.target
  App.sync_select_all_checkbox()
}

App.set_filter = (value) => {
  let filter = DOM.el(`#filter`)
  filter.value = value
  App.do_filter()
}

App.focus_filter = () => {
  let filter = DOM.el(`#filter`)
  filter.focus()
}

// Toggle Edit menu options that don't apply to the current selection (e.g. bulk edits).
App.prepare_user_edit_opts = (items) => {
  let msg = App.msg_user_edit

  if (!msg) {
    return
  }

  let dialog = DOM.el(`.dialog_container`, msg.content)

  if (!dialog) {
    return
  }

  let is_bulk = items.length > 1
  let has_other_users = items.some(x => parseInt(x.dataset.user_id, 10) !== App.user_id)
  let has_otp_users = items.some(x => x.dataset.otp === `Yes`)

  let visibility = {
    user_edit_opts_admin_no: has_other_users,
    user_edit_opts_admin_yes: has_other_users,
    user_edit_opts_name: !is_bulk,
    user_edit_opts_username: !is_bulk,
    user_edit_opts_password: !is_bulk,
    user_edit_opts_otp_no: has_otp_users,
  }

  for (let [id, visible] of Object.entries(visibility)) {
    let el = DOM.el(`#${id}`, dialog)

    if (!el) {
      continue
    }

    if (visible) {
      DOM.show(el)
    }
    else {
      DOM.hide(el)
    }
  }

  // Hide any dialog row whose buttons are all hidden so flex gaps don't leave blank rows.
  for (let row of DOM.els(`.dialog_row`, dialog)) {
    let btns = DOM.els(`.aero_button`, row)
    let any_visible = btns.some(b => !DOM.is_hidden(b))

    if (any_visible) {
      DOM.show(row)
    }
    else {
      DOM.hide(row)
    }
  }

  App.renumber_menu_buttons(dialog)
}

App.setup_edit = () => {
  let edit = DOM.el(`#edit`)

  if (!edit) {
    return
  }

  if (App.mode === `admin_users`) {
    App.setup_user_edit_opts()

    DOM.ev(edit, `click`, () => {
      let items = App.get_selected()

      if (items.length > 0) {
        App.prepare_user_edit_opts(items)
        let title
        let tooltip

        if (items.length === 1) {
          let raw = items[0].dataset.username || items[0].dataset.name || `User`
          let [short_name, full_name] = App.format_user_menu_name(raw)
          title = `Edit: ${short_name}`
          tooltip = `Edit: ${full_name}`
        }
        else {
          title = `Edit ${items.length} Users`
          tooltip = title
        }

        App.msg_show(`user_edit`, true, title, tooltip)
      }
      else {
        App.popmsg(`No users are selected`)
      }
    })
  }
  else if (App.mode === `admin_posts`) {
    App.setup_post_edit_opts()

    DOM.ev(edit, `click`, () => {
      if (App.get_selected().length > 0) {
        App.msg_show(`post_edit`)
      }
      else {
        App.popmsg(`No posts are selected`)
      }
    })
  }
}

App.key_events = () => {
  let filter = DOM.el(`#filter`)

  DOM.ev(document, `keydown`, (e) => {
    if (e.key === `Enter`) {
      if (App.no_mod(e)) {
        if (App.filter_focused()) {
          App.do_search()
        }
      }
    }
    else if (e.key === `Escape`) {
      if (App.no_mod(e)) {
        if (App.sample_open()) {
          App.close_sample()
        }
        else if (filter.value) {
          filter.value = ``
          App.do_filter()
        }
        else {
          App.focus_table()
        }
      }
    }
  })

  DOM.ev(document, `keyup`, (e) => {
    if (e.key === `ArrowLeft`) {
      if (App.modal_open()) {
        return
      }

      if (App.no_mod(e)) {
        if (App.sample_open()) {
          App.next_sample(`prev`)
        }
        else if (!App.filter_value()) {
          App.prev_page()
        }
      }
    }
    else if (e.key === `ArrowRight`) {
      if (App.modal_open()) {
        return
      }

      if (App.no_mod(e)) {
        if (App.sample_open()) {
          App.next_sample(`next`)
        }
        else if (!App.filter_value()) {
          App.next_page()
        }
      }
    }
  })
}

App.pointer_events = () => {
  DOM.ev(document, `click`, async (e) => {
    if (App.text_selected()) {
      return
    }

    App.doc_click(e, `click`)
  })

  DOM.ev(document, `middle_click`, async (e) => {
    if (App.text_selected()) {
      return
    }

    App.doc_click(e, `auxclick`)
  })

  DOM.ev(`#items`, `wheel`, (e) => {
    if (e.target.classList.contains(`sample`)) {
      let direction = e.deltaY > 0 ? `down` : `up`
      App.scroll_text(direction)
      e.stopPropagation()
      e.preventDefault()
    }
  })
}

App.setup_pages = () => {
  let prev_page = DOM.el(`#prev_page`)

  if (prev_page) {
    DOM.ev(prev_page, `click`, () => {
      if (!App.is_disabled(prev_page)) {
        App.prev_page()
      }
    })

    DOM.ev(prev_page, `middle_click`, (e) => {
      if (!App.is_disabled(prev_page)) {
        App.prev_page(true)
      }
    })
  }

  let next_page = DOM.el(`#next_page`)

  if (next_page) {
    DOM.ev(next_page, `click`, () => {
      if (!App.is_disabled(next_page)) {
        App.next_page()
      }
    })

    DOM.ev(next_page, `middle_click`, (e) => {
      if (!App.is_disabled(next_page)) {
        App.next_page(true)
      }
    })

    DOM.ev(next_page, `contextmenu`, (e) => {
      App.page_picker()
      e.preventDefault()
    })
  }

  let page_info = DOM.el(`#page_info`)

  DOM.ev(page_info, `click`, () => {
    if (App.is_touch()) {
      App.page_picker()
    }
  })

  DOM.ev(page_info, `contextmenu`, (e) => {
    App.page_picker()
    e.preventDefault()
  })
}

App.refresh = (new_tab = false) => {
  let ms = App.mode_string()
  let url = `/${ms}`
  App.goto_url(url, new_tab)
}

App.setup_sample_image = () => {
  let img = DOM.el(`#sample_image`)

  DOM.ev(img, `load`, () => {
    App.hide_sample_media(`image`)
  })

  DOM.ev(img, `error`, () => {
    DOM.hide(img)
  })

  DOM.ev(img, `dblclick`, () => {
    App.open_sample()
  })
}

App.setup_sample_video = () => {
  let video = DOM.el(`#sample_video`)

  DOM.ev(video, `play`, () => {
    App.hide_sample_media(`video`)
  })

  DOM.ev(video, `error`, () => {
    DOM.hide(video)
  })

  DOM.ev(video, `dblclick`, () => {
    App.open_sample()
  })
}

App.show_sample_image = (path, title = ``) => {
  App.hide_sample_media()
  App.set_sample_title(title)
  DOM.el(`#sample_image`).src = path
}

App.show_sample_video = (path, title) => {
  App.hide_sample_media()
  App.set_sample_title(title)
  let video = DOM.el(`#sample_video`)
  video.src = path
  video.play()
}

App.show_sample_text = async (path, title = ``, name = ``, req_id = 0) => {
  App.hide_sample_media()
  App.set_sample_title(title)
  let cached = name ? App.sample_cache[name] : null

  if (cached && (cached.text !== undefined)) {
    App.hide_sample_media(`text`)
    DOM.el(`#sample_text`).textContent = cached.text
    return
  }

  let response = await fetch(path)

  if (req_id && (req_id !== App.sample_req_id)) {
    return
  }

  if (response.ok) {
    let text = await response.text()

    if (req_id && (req_id !== App.sample_req_id)) {
      return
    }

    if (cached) {
      cached.text = text
    }

    App.hide_sample_media(`text`)
    DOM.el(`#sample_text`).textContent = text
  }
  else {
    App.feedback(response)
  }
}

App.render_sample_data = (data, title, name, req_id) => {
  if (!data || !data.ok) {
    App.hide_sample_media()
    App.set_sample_title(`No Sample | ${title}`)
    return
  }

  if (data.ext === `jpg`) {
    App.show_sample_image(data.path, title)
  }
  else if (data.ext === `mp3`) {
    App.show_sample_video(data.path, title)
  }
  else if (data.ext === `txt`) {
    App.show_sample_text(data.path, title, name, req_id)
  }
  else {
    App.hide_sample_media()
    App.set_sample_title(`No Sample | ${title}`)
  }
}

App.show_sample = async (item, from = `normal`) => {
  let name = item.dataset.post

  if (App.sample_name === name) {
    if (from === `normal`) {
      App.close_sample()
    }

    return
  }

  App.sample_name = name
  App.sample_req_id = (App.sample_req_id || 0) + 1
  let req_id = App.sample_req_id
  let title = item.dataset.title || item.dataset.original || item.dataset.full
  App.hide_sample_media()
  App.set_sample_title(title)
  DOM.show(`#sample_container`)
  App.check_sample_buttons()
  let cached = App.sample_cache[name]

  if (cached) {
    App.render_sample_data(cached, title, name, req_id)
    return
  }

  let response = await fetch(`/get_sample`, {
    method: `POST`,
    headers: {
      "Content-Type": `application/json`,
    },
    body: JSON.stringify({name}),
  })

  let json = await App.json(response)

  let entry = response.ok
    ? {ok: true, path: json.path, ext: json.ext}
    : {ok: false}

  if (response.ok || (response.status === 400) || (response.status === 404)) {
    App.sample_cache[name] = entry
  }

  if (req_id !== App.sample_req_id) {
    return
  }

  App.render_sample_data(entry, title, name, req_id)
}

App.scroll_text = (direction) => {
  let text = DOM.el(`#text_container`)

  if (!text) {
    return
  }

  if (direction === `up`) {
    text.scrollTop -= 25
  }
  else {
    text.scrollTop += 25
  }
}

App.close_sample = () => {
  App.hide_sample_media()
  DOM.el(`#sample_title`).textContent = ``
  DOM.hide(`#sample_container`)
  App.sample_name = ``
}

App.on_media_select_change = () => {
  App.do_search()
}

App.set_active_media_select = () => {
  let media_select = DOM.el(`#media_select`)

  if (media_select) {
    let value = App.media_type || `all`
    media_select.value = value
  }
}

App.get_page_size = () => {
  let page_select = DOM.el(`#page_select`)

  if (!page_select) {
    return ``
  }

  let value = page_select.value
  let psize

  if (value === `-`) {
    return
  }

  if (value === `Default`) {
    psize = `default`
  }
  else {
    psize = parseInt(value)
  }

  return psize
}

App.get_media_type = () => {
  let select = DOM.el(`#media_select`)

  if (!select) {
    return ``
  }

  return select.value
}

App.open_sample = (blank = false) => {
  if (blank) {
    App.open_tab(`/post/${App.sample_name}`)
  }
  else {
    App.location(`/post/${App.sample_name}`)
  }
}

App.setup_sample = () => {
  DOM.ev(`#sample_title`, `click`, () => {
    App.open_sample()
  })

  DOM.ev(`#sample_title`, `middle_click`, (e) => {
    App.open_sample(true)
  })

  DOM.ev(`#sample_prev`, `click`, () => {
    App.next_sample(`prev`)
  })

  DOM.ev(`#sample_next`, `click`, () => {
    App.next_sample(`next`)
  })

  DOM.ev(`#sample_close`, `click`, () => {
    App.close_sample()
  })

  App.setup_sample_image()
  App.setup_sample_video()
}

App.next_sample = (dir = `next`, just_check = false) => {
  let items = App.get_items()

  for (let [i, item] of items.entries()) {
    let name = item.dataset.post

    if (name === App.sample_name) {
      if (dir === `prev`) {
        if (i === 0) {
          return false
        }
      }
      else if (dir === `next`) {
        if (i === items.length - 1) {
          return false
        }
      }

      let next

      if (dir === `prev`) {
        next = items.at(i - 1)
      }
      else if (dir === `next`) {
        next = items.at(i + 1)
      }

      if (next) {
        if (next.dataset.post === App.sample_name) {
          continue
        }

        if (!just_check) {
          App.show_sample(next, dir)
        }

        return true
      }
    }
  }

  return false
}

App.hide_sample_media = (except = ``) => {
  if (except !== `image`) {
    let img = DOM.el(`#sample_image`)

    if (img) {
      img.removeAttribute(`src`)
      DOM.hide(img)
    }
  }

  if (except !== `video`) {
    let video = DOM.el(`#sample_video`)
    DOM.hide(video)
    video.pause()
    video.currentTime = 0
  }

  if (except !== `text`) {
    let text = DOM.el(`#sample_text`)
    text.textContent = ``
    DOM.hide(text)
  }

  if (except) {
    DOM.hide(`#sample_loading`)
    DOM.show(`#sample_${except}`)
  }
  else {
    DOM.show(`#sample_loading`)
  }
}

App.set_sample_title = (title) => {
  let el = DOM.el(`#sample_title`)
  el.textContent = title
}

App.sample_open = () => {
  return App.sample_name
}

App.prev_page = (open_tab = false) => {
  if (App.page > 1) {
    App.goto_page(App.page - 1, open_tab)
  }
}

App.next_page = (open_tab = false) => {
  if (App.has_next_page) {
    App.goto_page(App.page + 1, open_tab)
  }
}

App.doc_click = (e, mode) => {
  let item = e.target.closest(`.item`)
  App.active_item = item

  if (e.target.classList.contains(`select_checkbox`)) {
    App.on_checkbox_click(e)
  }
  else if (e.target.classList.contains(`admin_user`)) {
    let display_name = item.dataset.uploader || item.dataset.uname || item.dataset.name
    let username = item.dataset.username
    let name = display_name
    let tooltip = ``

    if (App.mode && App.mode.includes(`admin`) && username) {
      name = username

      if (display_name && (display_name !== username)) {
        tooltip = `${username} (${display_name})`
      }
    }
    else if (!name && App.is_admin) {
      name = username
    }

    App.show_user_opts(item.dataset.user_id, name, tooltip)
  }
  else if (e.target.classList.contains(`admin_ip`)) {
    let ip = item.dataset.ip

    if (ip) {
      App.do_search(ip, false, mode === `auxclick`)
    }
  }
  else if (e.target.classList.contains(`media_type`)) {
    let media_type = item.dataset.media_type
    let query

    if (media_type === `unknown`) {
      query = item.dataset.mtype_str
    }
    else {
      query = `media_type::${media_type}`
    }

    App.do_search(query, false, mode === `auxclick`)
  }
  else if (e.target.closest(`.sample`)) {
    App.show_sample(item)
  }
  else if (e.target.closest(`.inbox_open`)) {
    App.show_inbox_message(item)
  }
  else if (e.target.closest(`.header_text`)) {
    let header = e.target.closest(`.header_text`)
    let sort = header.dataset.sort

    if (sort) {
      App.do_sort(sort)
    }
  }
  else if (e.target.closest(`#sample_container`)) {
    // Do nothing
  }
  else {
    App.close_sample()
  }
}

App.check_sample_buttons = () => {
  let prev = App.next_sample(`prev`, true)
  let next = App.next_sample(`next`, true)

  if (prev) {
    DOM.el(`#sample_prev`).classList.remove(`disabled`)
  }
  else {
    DOM.el(`#sample_prev`).classList.add(`disabled`)
  }

  if (next) {
    DOM.el(`#sample_next`).classList.remove(`disabled`)
  }
  else {
    DOM.el(`#sample_next`).classList.add(`disabled`)
  }
}

App.focus_table = () => {
  DOM.el(`#items`).focus()
}

App.delete_all_items = (what, func) => {
  App.double_confirm(`Delete ALL ${what}`, func)
}

App.random_page = () => {
  App.show_random(`page`, false)
}

App.do_random_page = (media_type, new_tab = false) => {
  let ms = App.mode_string()
  let url = new URL(`/${ms}?random=true`, window.location.origin)

  if (media_type) {
    url.searchParams.set(`media_type`, media_type)
  }

  App.goto_url(url.href, new_tab)
}

App.page_picker = () => {
  App.setup_page_opts(true)
}

App.delete_messages = () => {
  if (App.selected_items.length === 0) {
    App.popmsg(`No items selected`)
    return
  }

  let s = App.singplural(`message`, App.selected_items.length)

  let confirm_args = {
    message: `Delete ${App.selected_items.length} ${s}`,
    callback_yes: () => {
      let messages = []

      for (let msg of App.selected_items) {
        messages.push(parseInt(msg.dataset.id, 10))
      }

      App.delete_selected_messages(messages)
    },
  }

  App.confirmbox(confirm_args)
}

App.delete_selected_messages = async (ids) => {
  let response = await fetch(`/delete_messages`, {
    method: `POST`,
    headers: {
      "Content-Type": `application/json`,
    },
    body: JSON.stringify({ids}),
  })

  if (App.handle_action_response(response)) {
    App.remove_messages(ids)
    return true
  }

  return false
}

App.remove_messages = (ids) => {
  for (let id of ids) {
    let el = DOM.el(`.item[data-id="${id}"]`)

    if (el) {
      el.remove()
    }
  }

  App.after_delete_items()
}

App.delete_all_messages = async () => {
  let response = await fetch(`/delete_all_messages`, {
    method: `POST`,
    headers: {
      "Content-Type": `application/json`,
    },
    body: JSON.stringify({}),
  })

  if (App.handle_action_response(response)) {
    App.location(`/inbox`)
  }
}

App.mark_selected_messages = (read) => {
  let items = App.get_selected()

  if (items.length === 0) {
    App.popmsg(`No items selected`)
    return
  }

  let target = read ? `1` : `0`

  let ids = items
    .filter(x => x.dataset.read !== target)
    .map(x => parseInt(x.dataset.id))

  if (ids.length === 0) {
    return
  }

  App.mark_messages_read(ids, read)
}

App.update_message_read_ui = (id, read) => {
  let el = DOM.el(`.item[data-id="${id}"]`)

  if (!el) {
    return
  }

  el.dataset.read = read ? `1` : `0`
  el.dataset.read_str = read ? `Read` : `Unread`
  let cell = DOM.el(`.inbox_status_cell`, el)

  if (cell) {
    cell.textContent = el.dataset.read_str
  }

  if (read) {
    el.classList.remove(`inbox_unread`)
  }
  else {
    el.classList.add(`inbox_unread`)
  }
}

App.mark_messages_read = async (ids, read) => {
  let response = await fetch(`/inbox/read`, {
    method: `POST`,
    headers: {
      "Content-Type": `application/json`,
    },
    body: JSON.stringify({ids, read}),
  })

  if (App.handle_action_response(response)) {
    for (let id of ids) {
      App.update_message_read_ui(id, read)
    }

    return true
  }

  return false
}

App.show_inbox_message = (item) => {
  if (!item) {
    return
  }

  let t = DOM.el(`#template_inbox_message`)

  if (!t) {
    return
  }

  if (!App.inbox_msg) {
    App.inbox_msg = Msg.factory()
  }

  App.inbox_msg.set(t.innerHTML)
  let id = parseInt(item.dataset.id)
  let subject = item.dataset.subject || `(No subject)`
  let sender = item.dataset.sender || `Anonymous`
  let date = item.dataset.date || ``
  let ago = item.dataset.ago || ``
  let body = item.dataset.body || ``
  DOM.el(`#inbox_msg_subject`).textContent = subject
  DOM.el(`#inbox_msg_sender`).textContent = `From: ${sender}`
  DOM.el(`#inbox_msg_date`).textContent = ago ? `${date} (${ago})` : date
  DOM.el(`#inbox_msg_body`).textContent = body
  let toggle_btn = DOM.el(`#inbox_msg_toggle_read`)
  let delete_btn = DOM.el(`#inbox_msg_delete`)
  let close_btn = DOM.el(`#inbox_msg_close`)

  function sync_toggle_label() {
    let is_read = item.dataset.read === `1`
    toggle_btn.textContent = is_read ? `Mark Unread` : `Mark Read`
  }

  if ((item.dataset.read === `0`) && !App.inbox_read_inflight.has(id)) {
    App.inbox_read_inflight.add(id)

    App.mark_messages_read([id], true).then((ok) => {
      if (ok) {
        sync_toggle_label()
      }
    }).finally(() => {
      App.inbox_read_inflight.delete(id)
    })
  }

  sync_toggle_label()

  DOM.ev(toggle_btn, `click`, async () => {
    if (App.inbox_read_inflight.has(id)) {
      return
    }

    App.inbox_read_inflight.add(id)

    try {
      let next_read = item.dataset.read !== `1`
      let ok = await App.mark_messages_read([id], next_read)

      if (ok) {
        sync_toggle_label()
      }
    }
    finally {
      App.inbox_read_inflight.delete(id)
    }
  })

  DOM.ev(delete_btn, `click`, () => {
    let confirm_args = {
      message: `Delete this message`,
      callback_yes: async () => {
        let ok = await App.delete_selected_messages([id])

        if (ok) {
          App.inbox_msg.close()
        }
      },
    }

    App.confirmbox(confirm_args)
  })

  DOM.ev(close_btn, `click`, () => {
    App.inbox_msg.close()
  })

  App.inbox_msg.show()
}