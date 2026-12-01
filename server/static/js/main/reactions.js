App.setup_reactions = () => {
  App.icons_loaded = false
  App.selected_icon = ``
  App.setup_reaction_opts()
  let reacts = DOM.el(`#reactions`)

  if (reacts) {
    DOM.ev(reacts, `click`, (e) => {
      let cmd_link = e.target.closest(`.cmd_link`)

      if (cmd_link && App.multimedia_embed() && !e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey) {
        e.preventDefault()
        e.stopPropagation()
        App.apply_cmd_spec(cmd_link.dataset.cmd)
        return
      }

      let el = e.target.closest(`.reaction_item`)
      App.active_item = el

      if (e.target.classList.contains(`reaction_uname`)) {
        App.show_user_opts(el.dataset.user_id, el.dataset.uname || e.target.textContent)
      }
      else if (e.target.classList.contains(`reaction_ago`)) {
        if (e.target.classList.contains(`button`)) {
          App.msg_show(`reaction`)
        }
      }
    })

    DOM.ev(reacts, `middle_click`, (e) => {
      let el = e.target.closest(`.reaction_item`)
      App.active_item = el

      if (e.target.classList.contains(`reaction_uname`)) {
        let user_id = el.dataset.user_id
        App.location(`/list/posts?user_id=${user_id}`)
      }
      else if (e.target.classList.contains(`reaction_edit`)) {
        App.active_item.dataset.id
        App.delete_reaction(el.dataset.id)
      }
    })
  }

  let react_btn = DOM.el(`#react_btn`)

  if (react_btn) {
    DOM.ev(react_btn, `click`, () => {
      App.react_prompt()
    })
  }

  let reverse_btn = DOM.el(`#reverse_btn`)

  if (reverse_btn) {
    DOM.ev(reverse_btn, `click`, () => {
      App.toggle_reverse()
    })
  }

  App.fill_reactions()
}

App.reversed = () => {
  return App.storage_value(`reversed_reactions`, false)
}

App.toggle_reverse = () => {
  App.storage.reversed_reactions = !App.reversed()
  App.save_storage()
  App.fill_reactions()
}

App.react_icons = async (id) => {
  if (!App.can_react) {
    App.close_modals()
    App.login_feedback()
    return
  }

  if (App.icons_loading) {
    return
  }

  if (!App.icons_loaded) {
    App.icons_loading = true

    try {
      if (!App.msg_icons) {
        App.msg_icons = Msg.factory({
          disable_content_padding: true,
          after_close: () => {
            if (Promptext.instance && Promptext.instance.is_open() && !App.is_touch()) {
              Promptext.instance.focus()
            }
          },
        })

        let t = DOM.el(`#template_icons`)
        App.msg_icons.set(t.innerHTML)
        App.add_icon_events()
      }

      await App.fill_icons()

      if (!App.icons_loaded) {
        return
      }
    }
    finally {
      App.icons_loading = false
    }
  }

  App.show_all_icons()
  App.shuffle_icons()
  App.icons_id = id
  App.msg_icons.show()
  let input = DOM.el(`#icons_input`)
  input.value = ``

  if (!App.is_touch()) {
    input.focus()
  }

  App.select_first_icon()
  App.update_icons_ui()
  DOM.el(`#icons`).scrollTop = 0
}

App.filter_icons = () => {
  let r_input = DOM.el(`#icons_input`)
  let value = r_input.value.trim().toLowerCase()
  let tokens = value ? value.split(/\s+/) : []
  let icons = DOM.el(`#icons`)
  let children = icons.children

  for (let child of children) {
    let name = (child.dataset.icon || child.textContent).toLowerCase()
    let matched = !child.dataset.picked && tokens.every(t => name.includes(t))

    if (matched) {
      DOM.show(child)
    }
    else {
      DOM.hide(child)
    }
  }

  App.select_first_icon()
  App.update_icons_ui()
  icons.scrollTop = 0
}

// Sync the clear button and empty-state notice with the current icon filter and list.
App.update_icons_ui = () => {
  let input = DOM.el(`#icons_input`)
  let clear = DOM.el(`#icons_clear`)
  let icons = DOM.el(`#icons`)
  let empty = DOM.el(`#icons_empty`)
  let has_visible = Array.from(icons.children).some(c => !DOM.is_hidden(c))

  if (input.value) {
    DOM.show(clear)
  }
  else {
    DOM.hide(clear)
  }

  if (has_visible) {
    DOM.show(icons)
    DOM.hide(empty)
  }
  else {
    empty.textContent = input.value.trim() ? `No results` : `No icons left`
    DOM.hide(icons)
    DOM.show(empty)
  }
}

// Highlight a single icon item as the active keyboard selection.
App.select_icon = (item) => {
  let icons = DOM.el(`#icons`)

  for (let child of icons.children) {
    child.classList.remove(`selected`)
  }

  if (item && !DOM.is_hidden(item)) {
    item.classList.add(`selected`)
    App.selected_icon = item.dataset.icon || item.textContent
  }
  else {
    App.selected_icon = ``
  }
}

App.select_first_icon = () => {
  let icons = DOM.el(`#icons`)

  for (let child of icons.children) {
    if (!DOM.is_hidden(child)) {
      App.select_icon(child)
      return
    }
  }

  App.select_icon(null)
}

App.esc_icons = () => {
  let r_input = DOM.el(`#icons_input`)

  if (r_input.value) {
    r_input.value = ``
    App.filter_icons()
  }
  else {
    App.msg_icons.close()
  }
}

// Insert the chosen (or keyboard-selected) icon and hide it from the open picker list.
App.enter_icons = (item) => {
  let icons = DOM.el(`#icons`)

  if (!item) {
    item = DOM.el(`.icon_item.selected`, icons)
  }

  if (!item || DOM.is_hidden(item) || item.dataset.picked) {
    return
  }

  let icon = item.dataset.icon || item.textContent

  if (Promptext.instance) {
    Promptext.instance.insert(`:${icon}:`, false)
  }

  let was_selected = item.classList.contains(`selected`)
  let visible = Array.from(icons.children).filter(c => !DOM.is_hidden(c))
  let idx = visible.indexOf(item)
  item.dataset.picked = `1`
  item.classList.remove(`selected`)
  DOM.hide(item)

  if (was_selected) {
    let next = visible[idx + 1] || visible[idx - 1] || null
    App.select_icon(next)
  }

  App.update_icons_ui()

  if (!App.is_touch()) {
    DOM.el(`#icons_input`).focus({preventScroll: true})
  }
}

App.hide_icons = () => {
  if (App.msg_icons) {
    App.msg_icons.close()
  }
}

App.up_icons = () => {
  let icons = DOM.el(`#icons`)
  let children = Array.from(icons.children)
  let visible = children.filter(c => !DOM.is_hidden(c))

  for (let [i, child] of visible.entries()) {
    if (child.classList.contains(`selected`)) {
      if (i > 0) {
        let prev = visible[i - 1]
        child.classList.remove(`selected`)
        prev.classList.add(`selected`)
        App.selected_icon = prev.textContent
        prev.scrollIntoView({block: `center`})
      }

      break
    }
  }
}

App.down_icons = () => {
  let icons = DOM.el(`#icons`)
  let children = Array.from(icons.children)
  let visible = children.filter(c => !DOM.is_hidden(c))

  for (let [i, child] of visible.entries()) {
    if (child.classList.contains(`selected`)) {
      if (i < (visible.length - 1)) {
        let next = visible[i + 1]
        child.classList.remove(`selected`)
        next.classList.add(`selected`)
        App.selected_icon = next.textContent
        next.scrollIntoView({block: `center`})
      }

      break
    }
  }
}

App.add_reaction = (reaction, check = true) => {
  let reactions = DOM.el(`#reactions`)
  DOM.show(reactions)
  reactions.appendChild(App.make_reaction(reaction))

  if (check) {
    App.check_reactions()
  }
}

App.check_reactions = () => {
  let reactions = DOM.els(`.reaction_item`).length

  if (reactions > 1) {
    DOM.show(`#reverse_container`)
  }

  if (reactions >= 3) {
    DOM.show(`#to_bottom_container`)
    DOM.show(`#totopia`)
  }
}

App.make_reaction = (reaction) => {
  let r = reaction
  let vitem
  vitem = DOM.create(`div`, `reaction_content`)
  vitem.innerHTML = App.text_html(r.value)

  if (!vitem) {
    return
  }

  let t = DOM.el(`#template_reaction_item`)
  let item = DOM.create(`div`, `reaction_item`)
  item.innerHTML = t.innerHTML
  let n = App.max_reaction_name_length
  let name = reaction.uname.substring(0, n).trim()
  DOM.el(`.reaction_uname`, item).textContent = name
  DOM.el(`.reaction_value`, item).appendChild(vitem)
  let ago = DOM.el(`.reaction_ago`, item)

  new Tooltip({
    element: ago,
    generate: () => {
      return dateFormat(r.date * 1000, `d mmmm yyyy hh:MM TT`)
    },
  })

  ago.textContent = reaction.ago
  item.dataset.id = r.id
  item.dataset.user_id = r.user_id
  item.dataset.username = r.username
  item.dataset.uname = r.uname
  item.dataset.value = r.value
  item.dataset.date = r.date

  if ((r.user_id === App.user_id) || App.is_admin) {
    ago.classList.add(`button`)
  }

  return item
}

App.icons_open = () => {
  return App.msg_icons && App.msg_icons.is_open()
}

// Return the set of icon names already present in the open reaction prompt.
App.chosen_icons = () => {
  let chosen = new Set()

  if (!Promptext.instance || !Promptext.instance.input) {
    return chosen
  }

  let value = Promptext.instance.input.value
  let matches = value.matchAll(/:([^:\s]+):/g)

  for (let match of matches) {
    chosen.add(match[1].toLowerCase())
  }

  return chosen
}

App.show_all_icons = () => {
  let icons = DOM.el(`#icons`)
  let chosen = App.chosen_icons()

  for (let child of icons.children) {
    let name = (child.dataset.icon || child.textContent).toLowerCase()

    if (chosen.has(name)) {
      child.dataset.picked = `1`
      DOM.hide(child)
    }
    else {
      delete child.dataset.picked
      DOM.show(child)
    }
  }
}

// Randomize the DOM order of loaded reaction icons without re-fetching.
App.shuffle_icons = () => {
  let icons = DOM.el(`#icons`)
  let items = App.shuffle_array(Array.from(icons.children))
  let fragment = document.createDocumentFragment()

  for (let item of items) {
    fragment.appendChild(item)
  }

  icons.appendChild(fragment)
}

App.get_reaction = (id) => {
  let reactions = DOM.el(`#reactions`)
  let item = reactions.querySelector(`[data-id="${id}"]`)
  return item
}

App.react_prompt = (id, initial_value = ``) => {
  let value

  if (id) {
    let r = App.get_reaction(id)
    value = r.dataset.value
  }
  else {
    value = initial_value || ``
  }

  let buttons = [
    {
      text: `Icons`,
      callback: () => {
        App.react_icons()
      },
    },
  ]

  if (App.multimedia_embed()) {
    buttons.push({
      text: `Cmd`,
      callback: () => {
        App.insert_cmd_reaction()
      },
    })
  }

  let prompt_args = {
    placeholder: `Write a text reaction`,
    max: App.max_reaction_length,
    multi: true,
    rows: 5,
    value,
    callback: (text) => {
      if (!text) {
        return
      }

      if (!App.can_react) {
        App.login_feedback()
        return
      }

      App.hide_icons()
      let n = App.max_reaction_length
      text = App.remove_multiple_empty_lines(text)
      text = App.replace_urls(text)
      text = text.trim()
      text = Array.from(text).slice(0, n).join(``).trim()

      if (!text) {
        return
      }

      if (App.contains_url(text)) {
        App.popmsg(`URLs are not allowed`, () => {
          if (Promptext.instance && Promptext.instance.msg.is_open()) {
            Promptext.instance.focus()
          }
        })

        return true
      }

      if (id) {
        App.edit_reaction(id, text)
      }
      else {
        App.send_reaction(text)
      }
    },
    buttons,
    on_input: () => {
      if (!App.can_react) {
        App.login_feedback()
        return ``
      }
    },
  }

  App.prompt_text(prompt_args)
}

App.send_reaction = async (text) => {
  if (!App.can_react) {
    return
  }

  text = text.trim()

  if (!text) {
    return
  }

  App.flash(`Sending`)
  let post_id = App.post.id
  let post_name = App.post.name

  let response = await fetch(`/react`, {
    method: `POST`,
    headers: {
      "Content-Type": `application/json`,
    },
    body: JSON.stringify({post_id, post_name, text}),
  })

  if (response.redirected) {
    App.close_flash()
    App.location(response.url)
    return
  }

  if (response.ok) {
    let json = await App.json(response)

    if (json && json.reaction) {
      App.post.reactions = App.post.reactions || []
      App.post.reactions.push(json.reaction)
      App.fill_reactions()

      if (!App.reversed()) {
        App.to_bottom()
      }
    }

    App.close_flash()
  }
  else {
    App.close_flash()
    App.feedback(response)
  }
}

App.edit_reaction = async (id, text) => {
  if (!App.can_react) {
    return
  }

  text = text.trim()

  if (!text) {
    return
  }

  let response = await fetch(`/edit_reaction`, {
    method: `POST`,
    headers: {
      "Content-Type": `application/json`,
    },
    body: JSON.stringify({id, text}),
  })

  if (response.redirected) {
    App.location(response.url)
    return
  }

  if (response.ok) {
    let json = await App.json(response)
    App.modify_reaction(json.reaction)
  }
  else {
    App.feedback(response)
  }
}

App.modify_reaction = (reaction) => {
  if (App.post && Array.isArray(App.post.reactions)) {
    let idx = App.post.reactions.findIndex(r => r.id === reaction.id)

    if (idx !== -1) {
      App.post.reactions[idx] = reaction
    }
  }

  let item = App.get_reaction(reaction.id)

  if (!item) {
    return
  }

  let new_item = App.make_reaction(reaction)
  item.replaceWith(new_item)

  if (App.sync_cmd_links) {
    App.sync_cmd_links()
  }
}

App.fill_reactions = () => {
  let reactions = App.post.reactions.slice(0)

  if (App.reversed()) {
    reactions.reverse()
  }

  let c = DOM.el(`#reactions`)
  c.innerHTML = ``

  for (let reaction of reactions) {
    App.add_reaction(reaction, false)
  }

  App.check_reactions()

  if (App.sync_cmd_links) {
    App.sync_cmd_links()
  }
}

App.delete_reaction = (id) => {
  let confirm_args = {
    message: `Delete this reaction`,
    callback_yes: () => {
      App.do_delete_reaction(id)
    },
  }

  App.confirmbox(confirm_args)
}

App.do_delete_reaction = async (id) => {
  let response = await fetch(`/delete_reaction`, {
    method: `POST`,
    headers: {
      "Content-Type": `application/json`,
    },
    body: JSON.stringify({id}),
  })

  if (response.redirected) {
    App.location(response.url)
    return
  }

  if (response.ok) {
    App.remove_reaction(id)
  }
  else {
    App.feedback(response)
  }
}

App.remove_reaction = (id) => {
  let num_id = parseInt(id, 10)

  if (App.post && Array.isArray(App.post.reactions)) {
    App.post.reactions = App.post.reactions.filter(r => r.id !== num_id)
  }

  let reactions = DOM.el(`#reactions`)
  let item = reactions.querySelector(`[data-id="${id}"]`)

  if (item) {
    item.remove()
  }

  let count = reactions.children.length

  if (count <= 1) {
    DOM.hide(`#reverse_container`)
  }

  if (count < 3) {
    DOM.hide(`#to_bottom_container`)
    DOM.hide(`#totopia`)
  }

  if (!count) {
    DOM.hide(reactions)
  }
}

App.add_icon_events = () => {
  let input = DOM.el(`#icons_input`)
  let clear = DOM.el(`#icons_clear`)
  let container = DOM.el(`#icons`)

  DOM.ev(input, `input`, () => {
    App.filter_icons()
  })

  DOM.ev(clear, `click`, () => {
    input.value = ``
    App.filter_icons()

    if (!App.is_touch()) {
      input.focus()
    }
  })

  DOM.ev(input, `keydown`, (e) => {
    if (e.key === `Escape`) {
      App.esc_icons()
      e.preventDefault()
      e.stopPropagation()
    }
    else if (e.key === `Enter`) {
      App.enter_icons()
      e.preventDefault()
      e.stopPropagation()
    }
    else if (e.key === `ArrowUp`) {
      App.up_icons()
      e.preventDefault()
    }
    else if (e.key === `ArrowDown`) {
      App.down_icons()
      e.preventDefault()
    }
  })

  DOM.ev(container, `click`, (e) => {
    let item = e.target.closest(`.icon_item`)

    if (item) {
      App.enter_icons(item)
    }
  })
}

App.fill_icons = async () => {
  App.flash(`Fetching`)
  let container = DOM.el(`#icons`)
  let response = await fetch(`/get_icons`)
  App.close_flash()

  if (!response.ok) {
    App.feedback(response)
    return
  }

  App.icons_loaded = true
  let json = await App.json(response)
  let fragment = document.createDocumentFragment()

  for (let icon of json.icons) {
    let item = DOM.create(`div`, `icon_item`)
    let text = DOM.create(`div`, `icon_item_text`)
    text.textContent = icon
    item.appendChild(text)
    let img = DOM.create(`img`, `icon_item_img`)
    img.loading = `lazy`
    img.src = `/static/icons/${icon}.gif`
    item.appendChild(img)
    item.dataset.icon = icon
    fragment.appendChild(item)
  }

  container.appendChild(fragment)
}