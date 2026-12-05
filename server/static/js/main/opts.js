App.make_opts = (args = {}) => {
  let def_args = {
    show: false,
    parent: ``,
    title: ``,
    title_tooltip: ``,
  }

  App.fill_def_args(def_args, args)
  let name = args.name
  let msg_name = `msg_${name}`

  if (App[msg_name]) {
    if (args.title) {
      App.set_msg_title(App[msg_name], args.title, args.title_tooltip)
    }

    if (args.show) {
      App[msg_name].show()
    }

    return
  }

  let enable_titlebar = Boolean(args.title)

  App[msg_name] = Msg.factory({
    enable_titlebar,
    window_x: `floating_right`,
    center_titlebar: true,
    after_show: () => {
      let selection = window.getSelection()
      selection.removeAllRanges()
      App.current_msg = msg_name

      if (App.on_menu_opts_show) {
        App.on_menu_opts_show(name)
      }
    },
    after_close: () => {
      if (App.on_menu_opts_close) {
        App.on_menu_opts_close(name)
      }
    },
  })

  let t = DOM.el(`#template_${name}_opts`)
  App[msg_name].set(t.innerHTML)

  if (args.title) {
    App.set_msg_title(App[msg_name], args.title, args.title_tooltip)
  }

  App[msg_name].hb_parent = args.parent
  args.setup()

  // Show a placeholder message instead of rendering an empty menu box.
  let container = DOM.el(`.dialog_container`, App[msg_name].content)

  if (container && !DOM.el(`.aero_button`, container) && !DOM.el(`.dialog_empty`, container)) {
    let empty = DOM.create(`div`, `dialog_empty`)
    empty.textContent = `No items available`
    container.appendChild(empty)
  }

  if (args.parent) {
    let c = DOM.el(`.dialog_container`, App[msg_name].content)
    let btn = DOM.create(`div`, `aero_button`, `${name}_opts_back`)
    btn.textContent = `Back`
    c.appendChild(btn)

    App.bind_button({
      what: `${name}_opts_back`,
      func: () => {
        App.menu_go_back(msg_name)
      },
      icon: `<`,
    })
  }

  if (args.show) {
    App[msg_name].show()
  }
}

App.menu_go_back = (msg_name) => {
  let msg = App[msg_name]

  if (!msg) {
    return
  }

  let parent = msg.hb_parent

  if (!parent) {
    return
  }

  App[`setup_${parent}_opts`](true)
}

App.setup_menu_opts = (show = false) => {
  let name = `menu`

  App.make_opts({
    name,
    show,
    title: App.main_title,
    setup: () => {
      App.bind_button({
        what: `${name}_opts_upload`,
        func: () => {
          App.location(`/`)
        },
        mfunc: () => {
          App.open_tab(`/`)
        },
        icon: App.icon(`upload`),
      })

      App.bind_button({
        what: `${name}_opts_fresh`,
        func: () => {
          App.location(`/fresh`)
        },
        mfunc: () => {
          App.open_tab(`/fresh`)
        },
        icon: App.icon(`fresh`),
      })

      App.bind_button({
        what: `${name}_opts_explore`,
        func: () => {
          App.show_explore()
        },
        mfunc: () => {
          App.random_post()
        },
        icon: App.icon(`explore`),
        close: false,
      })

      App.bind_button({
        what: `${name}_opts_browse`,
        func: () => {
          App.setup_browse_opts(true, name)
        },
        icon: App.icon(`browse`),
      })

      App.bind_button({
        what: `${name}_opts_admin`,
        func: () => {
          App.setup_admin_opts(true, name)
        },
        icon: App.icon(`admin`),
      })

      App.bind_button({
        what: `${name}_opts_search`,
        func: () => {
          App.setup_search_opts(true, name)
        },
        icon: App.icon(`search`),
      })

      App.bind_button({
        what: `${name}_opts_links`,
        func: () => {
          App.setup_link_opts(true, name)
        },
        icon: App.icon(`links`),
      })

      App.bind_button({
        what: `${name}_opts_you`,
        func: () => {
          App.setup_you_opts(true, name)
        },
        icon: App.icon(`you`),
      })

      App.bind_button({
        what: `${name}_opts_login`,
        func: () => {
          App.location(`/login`)
        },
        mfunc: () => {
          App.open_tab(`/login`)
        },
        icon: App.icon(`login`),
      })

      App.bind_button({
        what: `${name}_opts_register`,
        func: () => {
          App.location(`/register`)
        },
        mfunc: () => {
          App.open_tab(`/register`)
        },
        icon: App.icon(`register`),
      })
    },
  })
}

App.setup_upload_opts = (show = false) => {
  let name = `upload`

  App.make_opts({
    name,
    show,
    setup: () => {
      App.bind_button({
        what: `${name}_opts_sort`,
        func: () => {
          App.sort_files()
        },
        icon: App.icon(`sort`),
        title: `Sort files alphabetically`,
      })

      App.bind_button({
        what: `${name}_opts_magic`,
        func: () => {
          if (App.check_all_magic()) {
            App.submit_form(true, {check_magic: true})
          }
        },
        icon: App.icon(`magic`),
        title: `Upload and perform some conversions on the file(s)`,
      })
    },
  })
}

App.get_you_title = () => {
  let [short_name, full_name] = App.format_user_menu_name(App.user_name)
  let tooltip = App.username || full_name

  if ((short_name !== full_name) && App.username) {
    tooltip = `${full_name} (${App.username})`
  }

  return [short_name, tooltip]
}

App.update_you_title = () => {
  let [title, tooltip] = App.get_you_title()
  App.set_msg_title(`you`, title, tooltip)
}

App.setup_you_opts = (show = false, parent = ``) => {
  let name = `you`
  let user_id = App.user_id
  let [title, title_tooltip] = App.get_you_title()

  App.make_opts({
    name,
    show,
    parent,
    title,
    title_tooltip,
    setup: () => {
      App.bind_button({
        what: `${name}_opts_browse`,
        func: () => {
          App.setup_browse_opts(true, name, user_id)
        },
        icon: App.icon(`browse`),
        title: `Browse your posts and reactions`,
      })

      App.bind_button({
        what: `${name}_opts_explore`,
        func: () => {
          App.show_explore(`menu`, false, user_id, name)
        },
        mfunc: () => {
          App.random_post(user_id)
        },
        icon: App.icon(`explore`),
        close: false,
        title: `Explore your posts`,
      })

      App.bind_button({
        what: `${name}_opts_edit_settings`,
        func: () => {
          App.show_settings()
        },
        icon: App.icon(`settings`),
        close: false,
        title: `Change your personal and account settings`,
      })

      App.bind_button({
        what: `${name}_opts_welcome`,
        func: () => {
          App.location(`/welcome`)
        },
        mfunc: () => {
          App.open_tab(`/welcome`)
        },
        icon: App.icon(`welcome`),
        title: `Replay the welcome screen`,
      })

      App.bind_button({
        what: `${name}_opts_logout`,
        func: () => {
          let confirm_args = {
            message: `Visne profecto discedere`,
            callback_yes: () => {
              let form = DOM.create(`form`)
              form.method = `POST`
              form.action = `/logout`
              document.body.appendChild(form)
              form.submit()
            },
          }

          App.confirmbox(confirm_args)
        },
        icon: App.icon(`logout`),
        title: `Log out of your session`,
      })
    },
  })
}

App.setup_sort_opts = (show = false) => {
  let name = `sort`

  App.make_opts({
    name,
    show,
    setup: () => {
      App.bind_button({
        what: `${name}_opts_asc_all`,
        func: () => {
          App.sort_action(App.sort_what, false, false)
        },
        icon: App.icon(`asc`, false),
      })

      App.bind_button({
        what: `${name}_opts_desc_all`,
        func: () => {
          App.sort_action(App.sort_what, true)
        },
        icon: App.icon(`desc`),
      })

      App.bind_button({
        what: `${name}_opts_asc_page`,
        func: () => {
          App.sort_action(App.sort_what, false, true)
        },
        icon: App.icon(`asc`, false),
      })

      App.bind_button({
        what: `${name}_opts_desc_page`,
        func: () => {
          App.sort_action(App.sort_what, true, true)
        },
        icon: App.icon(`desc`),
      })
    },
  })
}

App.setup_user_opts = (show = false, parent = ``) => {
  let name = `user`
  let [title, full_name] = App.format_user_menu_name(App.user_opts_name)
  let title_tooltip = App.user_opts_tooltip || full_name

  App.make_opts({
    name,
    show,
    parent,
    title,
    title_tooltip,
    setup: () => {
      App.bind_button({
        what: `${name}_opts_posts`,
        func: () => {
          if (!App.is_reader) {
            App.login_feedback()
            return
          }

          let user_id = App.user_opts_user_id

          if (App.mode.includes(`admin`)) {
            App.location(`/admin/posts?user_id=${user_id}`)
          }
          else {
            App.location(`/list/posts?user_id=${user_id}`)
          }
        },
        mfunc: () => {
          if (!App.is_reader) {
            App.login_feedback()
            return
          }

          let user_id = App.user_opts_user_id

          if (App.mode.includes(`admin`)) {
            App.open_tab(`/admin/posts?user_id=${user_id}`)
          }
          else {
            App.open_tab(`/list/posts?user_id=${user_id}`)
          }
        },
        icon: App.icon(`posts`),
      })

      App.bind_button({
        what: `${name}_opts_reactions`,
        func: () => {
          if (!App.is_reader) {
            App.login_feedback()
            return
          }

          let user_id = App.user_opts_user_id

          if (App.mode.includes(`admin`)) {
            App.location(`/admin/reactions?user_id=${user_id}`)
          }
          else {
            App.location(`/list/reactions?user_id=${user_id}`)
          }
        },
        mfunc: () => {
          if (!App.is_reader) {
            App.login_feedback()
            return
          }

          let user_id = App.user_opts_user_id

          if (App.mode.includes(`admin`)) {
            App.open_tab(`/admin/reactions?user_id=${user_id}`)
          }
          else {
            App.open_tab(`/list/reactions?user_id=${user_id}`)
          }
        },
        icon: App.icon(`reactions`),
      })

      let admin_mode = App.mode && App.mode.includes(`admin`)

      App.bind_button({
        what: `${name}_opts_user`,
        func: () => {
          if (!App.is_admin) {
            App.login_feedback()
            return
          }

          if (admin_mode) {
            let user_id = App.user_opts_user_id
            App.location(`/edit_user/${user_id}`)
          }
          else {
            App.setup_user_admin_opts(true, name)
          }
        },
        mfunc: () => {
          if (!App.is_admin) {
            App.login_feedback()
            return
          }

          if (admin_mode) {
            let user_id = App.user_opts_user_id
            App.open_tab(`/edit_user/${user_id}`)
          }
          else {
            App.setup_user_admin_opts(true, name)
          }
        },
        icon: admin_mode ? App.icon(`edit`) : App.icon(`admin`),
      })
    },
  })
}

App.format_user_menu_name = (name) => {
  let raw = (name || ``).toString().trim()

  if (!raw) {
    return [`Nameless`, `Nameless`]
  }

  let max = 16
  let chars = Array.from(raw)

  if (chars.length > max) {
    return [`${chars.slice(0, max).join(``).trimEnd()}...`, raw]
  }

  return [raw, raw]
}

App.update_user_opts_title = (name, prefix = ``) => {
  let [short_name, full_name] = App.format_user_menu_name(App.user_opts_name)
  let base_tooltip = App.user_opts_tooltip || full_name
  let title = prefix ? `${prefix}: ${short_name}` : short_name
  let tooltip = prefix ? `${prefix}: ${base_tooltip}` : base_tooltip
  App.set_msg_title(name, title, tooltip)
}

App.show_user_opts = (user_id, name = ``, tooltip = ``) => {
  App.user_opts_user_id = user_id
  App.user_opts_name = name
  App.user_opts_tooltip = tooltip
  App.setup_user_opts()
  App.update_user_opts_title(`user`)
  App.msg_show(`user`)
}

App.setup_user_admin_opts = (show = false, parent = ``) => {
  if (!App.is_admin) {
    return
  }

  let name = `user_admin`
  let [short_name, full_name] = App.format_user_menu_name(App.user_opts_name)
  let base_tooltip = App.user_opts_tooltip || full_name
  let title = `Admin: ${short_name}`
  let title_tooltip = `Admin: ${base_tooltip}`

  App.make_opts({
    name,
    show: false,
    parent,
    title,
    title_tooltip,
    setup: () => {
      App.bind_button({
        what: `${name}_opts_posts`,
        func: () => {
          if (!App.is_admin) {
            App.login_feedback()
            return
          }

          let user_id = App.user_opts_user_id
          App.location(`/admin/posts?user_id=${user_id}`)
        },
        mfunc: () => {
          if (!App.is_admin) {
            App.login_feedback()
            return
          }

          let user_id = App.user_opts_user_id
          App.open_tab(`/admin/posts?user_id=${user_id}`)
        },
        icon: App.icon(`posts`),
      })

      App.bind_button({
        what: `${name}_opts_reactions`,
        func: () => {
          if (!App.is_admin) {
            App.login_feedback()
            return
          }

          let user_id = App.user_opts_user_id
          App.location(`/admin/reactions?user_id=${user_id}`)
        },
        mfunc: () => {
          if (!App.is_admin) {
            App.login_feedback()
            return
          }

          let user_id = App.user_opts_user_id
          App.open_tab(`/admin/reactions?user_id=${user_id}`)
        },
        icon: App.icon(`reactions`),
      })

      App.bind_button({
        what: `${name}_opts_edit`,
        func: () => {
          if (!App.is_admin) {
            App.login_feedback()
            return
          }

          let user_id = App.user_opts_user_id
          App.location(`/edit_user/${user_id}`)
        },
        mfunc: () => {
          if (!App.is_admin) {
            App.login_feedback()
            return
          }

          let user_id = App.user_opts_user_id
          App.open_tab(`/edit_user/${user_id}`)
        },
        icon: App.icon(`edit`),
      })
    },
  })

  App.update_user_opts_title(name, `Admin`)

  if (show) {
    App.msg_user_admin.show()
  }
}

App.setup_reaction_opts = (show = false) => {
  let name = `reaction`

  App.make_opts({
    name,
    show,
    setup: () => {
      App.bind_button({
        what: `${name}_opts_edit`,
        func: () => {
          let id = App.active_item.dataset.id
          App.react_prompt(id)
        },
        icon: App.icon(`edit`),
      })

      App.bind_button({
        what: `${name}_opts_delete`,
        func: () => {
          let id = App.active_item.dataset.id
          App.delete_reaction(id)
        },
        icon: App.icon(`delete`),
      })
    },
  })
}

// Open the Browse submenu for either all content or a specific user.
App.setup_browse_opts = (show = false, parent = ``, user_id = 0) => {
  let name = `browse`
  App.browse_user_id = user_id || 0
  let title = `Browse`
  let title_tooltip = ``

  if (App.browse_user_id) {
    let [short_name, full_name] = App.format_user_menu_name(App.user_name)
    title = `Browse: ${short_name}`

    if (short_name !== full_name) {
      title_tooltip = `Browse: ${full_name}`
    }
  }

  function get_path(what) {
    if (App.browse_user_id) {
      return `/list/${what}?user_id=${App.browse_user_id}`
    }

    return `/list/${what}`
  }

  App.make_opts({
    name,
    show: false,
    parent,
    title,
    title_tooltip,
    setup: () => {
      App.bind_button({
        what: `${name}_opts_posts`,
        func: () => {
          App.location(get_path(`posts`))
        },
        mfunc: () => {
          App.open_tab(get_path(`posts`))
        },
        icon: App.icon(`posts`),
      })

      App.bind_button({
        what: `${name}_opts_reactions`,
        func: () => {
          App.location(get_path(`reactions`))
        },
        mfunc: () => {
          App.open_tab(get_path(`reactions`))
        },
        icon: App.icon(`reactions`),
      })
    },
  })

  if (App.msg_browse) {
    App.msg_browse.hb_parent = parent
    let posts_btn = DOM.el(`#${name}_opts_posts`, App.msg_browse.content)
    let reactions_btn = DOM.el(`#${name}_opts_reactions`, App.msg_browse.content)

    if (posts_btn) {
      posts_btn.title = App.browse_user_id ? `See your posts` : ``
    }

    if (reactions_btn) {
      reactions_btn.title = App.browse_user_id ? `See your reactions` : ``
    }
  }

  if (show) {
    App.msg_browse.show()
  }
}

App.setup_next_buttons = () => {
  function make(type) {
    let el = DOM.el(`#explore_next_${type}`)
    let label = type

    if (type === `any`) {
      label = `post`
    }

    el.title = `Go to the next ${label} chronologically`

    DOM.ev(el, `click`, () => {
      App.close_modals()
      App.next_action(type, false, App.explore_user_id)
    })

    DOM.ev(el, `middle_click`, (e) => {
      App.next_action(type, true, App.explore_user_id)
    })
  }

  make(`any`)

  for (let m_type of App.media_types) {
    make(m_type)
  }
}

App.setup_random_opts = (show = false, parent = ``, name = `explore`, title = ``, title_tooltip = ``) => {
  // When overview is enabled, Explore underlines the active roll type instead of the current post type.
  let use_post_highlight = (name !== `explore`) || !App.show_overview

  function make(type) {
    let cls = ``

    if (use_post_highlight && App.post && (type === App.post.media_type)) {
      cls = `button_highlight`
    }

    let label = type

    if (type === `any`) {
      label = `post`
    }

    App.bind_button({
      what: `${name}_opts_${type}`,
      func: () => {
        let user_id = name === `explore` ? App.explore_user_id : 0
        App.random_action(type, false, user_id)
      },
      mfunc: () => {
        let user_id = name === `explore` ? App.explore_user_id : 0
        App.random_action(type, true, user_id)
      },
      icon: App.media_icon(type),
      class: cls,
      close_all: true,
      title: `Go to a random ${label}`,
    })
  }

  let menu_title = title || (name === `explore` ? `Explore` : `Random`)

  App.make_opts({
    name,
    show,
    parent,
    title: menu_title,
    title_tooltip,
    setup: () => {
      make(`any`)

      for (let m_type of App.media_types) {
        make(m_type)
      }

      if (name === `explore`) {
        App.setup_next_buttons()
        App.setup_overview()
      }
    },
  })
}

App.setup_admin_opts = (show = false, parent = ``) => {
  let name = `admin`

  App.make_opts({
    name,
    show,
    parent,
    title: `Admin`,
    setup: () => {
      App.bind_button({
        what: `${name}_opts_posts`,
        func: () => {
          App.location(`/admin/posts`)
        },
        mfunc: () => {
          App.open_tab(`/admin/posts`)
        },
        icon: App.icon(`posts`),
      })

      App.bind_button({
        what: `${name}_opts_reactions`,
        func: () => {
          App.location(`/admin/reactions`)
        },
        mfunc: () => {
          App.open_tab(`/admin/reactions`)
        },
        icon: App.icon(`reactions`),
      })

      App.bind_button({
        what: `${name}_opts_users`,
        func: () => {
          App.location(`/admin/users`)
        },
        mfunc: () => {
          App.open_tab(`/admin/users`)
        },
        icon: App.icon(`users`),
      })

      App.bind_button({
        what: `${name}_opts_inbox`,
        func: () => {
          App.location(`/inbox`)
        },
        mfunc: () => {
          App.open_tab(`/inbox`)
        },
        icon: App.icon(`inbox`),
      })
    },
  })
}

App.setup_link_opts = (show = false, parent = ``) => {
  let name = `link`

  App.make_opts({
    name,
    show,
    parent,
    title: `Links`,
    setup: () => {
      let c = DOM.el(`#links_container`)

      for (let [i, link] of App.links.entries()) {
        let item = DOM.create(`div`, `aero_button`, `${name}_opts_${i}`)
        item.textContent = link.name
        c.appendChild(item)

        App.bind_button({
          what: `${name}_opts_${i}`,
          func: () => {
            App.open_tab(link.url, link.target)
          },
          mfunc: () => {
            App.open_tab(link.url)
          },
          icon: link.icon,
          title: link.info || link.url,
        })
      }
    },
  })
}

App.setup_edit_post_opts = (show = false) => {
  let name = `edit_post`

  App.make_opts({
    name,
    show,
    setup: () => {
      App.bind_button({
        what: `${name}_opts_title`,
        func: () => {
          App.edit_title()
        },
        icon: App.icon(`edit`),
      })

      App.bind_button({
        what: `${name}_opts_description`,
        func: () => {
          App.edit_description()
        },
        icon: App.icon(`edit`),
      })

      App.bind_button({
        what: `${name}_opts_filename`,
        func: () => {
          App.edit_filename()
        },
        icon: App.icon(`filename`),
      })

      App.bind_button({
        what: `${name}_opts_privacy`,
        func: () => {
          App.setup_edit_privacy_opts(true, name)
        },
        icon: App.icon(App.post.privacy),
      })

      App.bind_button({
        what: `${name}_opts_delete`,
        func: () => {
          App.delete_post()
        },
        icon: App.icon(`delete`),
      })
    },
  })
}

App.setup_edit_privacy_opts = (show = false, parent = ``) => {
  let name = `edit_privacy`

  App.make_opts({
    name,
    show,
    parent,
    title: `Privacy`,
    setup: () => {
      App.bind_button({
        what: `${name}_opts_public`,
        func: () => {
          App.edit_privacy(`public`)
        },
        icon: App.icon(`public`),
      })

      App.bind_button({
        what: `${name}_opts_private`,
        func: () => {
          App.edit_privacy(`private`)
        },
        icon: App.icon(`private`),
      })
    },
  })
}

App.setup_user_edit_opts = (show = false) => {
  let name = `user_edit`

  App.make_opts({
    name,
    show,
    title: `Edit Users`,
    setup: () => {
      App.bind_button({
        what: `${name}_opts_poster_no`,
        func: () => {
          App.mod_user(`poster`, 0, `bool`)
        },
      })

      App.bind_button({
        what: `${name}_opts_poster_yes`,
        func: () => {
          App.mod_user(`poster`, 1, `bool`)
        },
      })

      App.bind_button({
        what: `${name}_opts_reader_no`,
        func: () => {
          App.mod_user(`reader`, 0, `bool`)
        },
      })

      App.bind_button({
        what: `${name}_opts_reader_yes`,
        func: () => {
          App.mod_user(`reader`, 1, `bool`)
        },
      })

      App.bind_button({
        what: `${name}_opts_lister_no`,
        func: () => {
          App.mod_user(`lister`, 0, `bool`)
        },
      })

      App.bind_button({
        what: `${name}_opts_lister_yes`,
        func: () => {
          App.mod_user(`lister`, 1, `bool`)
        },
      })

      App.bind_button({
        what: `${name}_opts_reacter_no`,
        func: () => {
          App.mod_user(`reacter`, 0, `bool`)
        },
      })

      App.bind_button({
        what: `${name}_opts_reacter_yes`,
        func: () => {
          App.mod_user(`reacter`, 1, `bool`)
        },
      })

      App.bind_button({
        what: `${name}_opts_mage_no`,
        func: () => {
          App.mod_user(`mage`, 0, `bool`)
        },
      })

      App.bind_button({
        what: `${name}_opts_mage_yes`,
        func: () => {
          App.mod_user(`mage`, 1, `bool`)
        },
      })

      App.bind_button({
        what: `${name}_opts_apiuser_no`,
        func: () => {
          App.mod_user(`apiuser`, 0, `bool`)
        },
      })

      App.bind_button({
        what: `${name}_opts_apiuser_yes`,
        func: () => {
          App.mod_user(`apiuser`, 1, `bool`)
        },
      })

      App.bind_button({
        what: `${name}_opts_admin_no`,
        func: () => {
          App.mod_user(`admin`, 0, `bool`)
        },
      })

      App.bind_button({
        what: `${name}_opts_admin_yes`,
        func: () => {
          App.mod_user(`admin`, 1, `bool`)
        },
      })

      App.bind_button({
        what: `${name}_opts_rpm`,
        func: () => {
          App.user_mod_input(`rpm`, ``, `number`)
        },
      })

      App.bind_button({
        what: `${name}_opts_max_size`,
        func: () => {
          App.user_mod_input(`max_size`, ``, `number`)
        },
      })

      App.bind_button({
        what: `${name}_opts_mark`,
        func: () => {
          let items = App.get_selected()
          let cur = items.length === 1 ? items[0].dataset.mark || `` : ``
          App.user_mod_input(`mark`, cur, `string`)
        },
      })

      App.bind_button({
        what: `${name}_opts_name`,
        func: () => {
          let items = App.get_selected()
          let cur = items.length === 1 ? items[0].dataset.name || `` : ``
          App.user_mod_input(`name`, cur, `string`)
        },
      })

      App.bind_button({
        what: `${name}_opts_username`,
        func: () => {
          let items = App.get_selected()
          let cur = items.length === 1 ? items[0].dataset.username || `` : ``
          App.user_mod_input(`username`, cur, `string`)
        },
      })

      App.bind_button({
        what: `${name}_opts_password`,
        func: () => {
          App.user_mod_input(`password`, ``, `password`)
        },
      })

      App.bind_button({
        what: `${name}_opts_otp_no`,
        func: () => {
          App.mod_user(`otp`, 0, `bool`)
        },
      })
    },
  })
}

App.setup_post_edit_opts = (show = false) => {
  let name = `post_edit`

  App.make_opts({
    name,
    show,
    setup: () => {
      App.bind_button({
        what: `${name}_opts_title`,
        func: () => {
          App.edit_post_title()
        },
        icon: App.icon(`edit`),
      })

      App.bind_button({
        what: `${name}_opts_public`,
        func: () => {
          App.edit_post_privacy(`public`)
        },
        icon: App.icon(`public`),
      })

      App.bind_button({
        what: `${name}_opts_private`,
        func: () => {
          App.edit_post_privacy(`private`)
        },
        icon: App.icon(`private`),
      })
    },
  })
}

App.setup_page_opts = (show = false) => {
  let name = `page`

  function make(num) {
    App.bind_button({
      what: `${name}_opts_${num}`,
      func: () => {
        App.goto_page(num)
      },
      mfunc: () => {
        App.goto_page(num, true)
      },
      icon: App.icon(`page`),
    })
  }

  App.make_opts({
    name,
    show,
    setup: () => {
      for (let n = 1; n <= 9; n++) {
        make(n)
      }
    },
  })
}

App.setup_volume_opts = (show = false) => {
  let icon
  let name = `volume`

  function make(num) {
    if (num > 75) {
      icon = `volume_max`
    }
    else if ((num <= 75) && (num > 25)) {
      icon = `volume_mid`
    }
    else if (num >= 0) {
      icon = `volume_min`
    }

    let vol = num / 100

    App.bind_button({
      what: `${name}_opts_${num}`,
      func: () => {
        App.set_volume(vol)
      },
      mfunc: () => {
        App.set_volume(vol, true)
      },
      icon: App.icon(icon),
    })
  }

  App.make_opts({
    name,
    show,
    setup: () => {
      for (let n of [100, 75, 50, 25, 0]) {
        make(n)
      }
    },
  })
}

App.setup_search_opts = (show = false, parent = `menu`) => {
  let name = `search`

  App.make_opts({
    name,
    show,
    parent,
    title: `Search`,
    setup: () => {
      App.bind_button({
        what: `${name}_opts_posts`,
        func: () => {
          App.prompt_search(`posts`)
        },
        icon: App.icon(`posts`),
      })

      App.bind_button({
        what: `${name}_opts_reactions`,
        func: () => {
          App.prompt_search(`reactions`)
        },
        icon: App.icon(`reactions`),
      })

      App.bind_button({
        what: `${name}_opts_users`,
        func: () => {
          App.prompt_search(`users`)
        },
        icon: App.icon(`users`),
      })
    },
  })
}

App.setup_video_commands_opts = (show = false, parent = ``) => {
  let name = `video_commands`

  App.make_opts({
    name,
    show,
    parent,
    setup: () => {
      App.bind_button({
        what: `${name}_opts_jump`,
        func: () => {
          App.video_jump()
        },
        icon: App.icon(`jump`),
      })

      App.bind_button({
        what: `${name}_opts_rewind`,
        func: () => {
          App.video_rewind()
        },
        mfunc: () => {
          App.video_rewind(5)
        },
        mclose: false,
        icon: App.icon(`rewind`),
      })

      App.bind_button({
        what: `${name}_opts_speed`,
        func: () => {
          App.show_video_speed_menu()
        },
        icon: App.icon(`speed`),
      })

      App.bind_button({
        what: `${name}_opts_pitch`,
        func: () => {
          App.show_video_pitch_menu()
        },
        icon: App.icon(`pitch`),
      })

      App.bind_button({
        what: `${name}_opts_reverb`,
        func: () => {
          App.show_video_reverb_menu()
        },
        icon: App.icon(`reverb`),
      })

      App.bind_button({
        what: `${name}_opts_bass`,
        func: () => {
          App.show_video_bass_menu()
        },
        icon: App.icon(`bass`),
      })

      App.bind_button({
        what: `${name}_opts_treble`,
        func: () => {
          App.show_video_treble_menu()
        },
        icon: App.icon(`treble`),
      })

      App.bind_button({
        what: `${name}_opts_fade`,
        func: () => {
          App.show_video_fade_menu()
        },
        icon: App.icon(`fade_in`),
      })

      App.bind_button({
        what: `${name}_opts_more`,
        func: () => {
          App.show_video_more_menu()
        },
        icon: App.icon(`more`),
      })
    },
  })

  App.sync_video_commands_menu()
}

App.setup_image_commands_opts = (show = false, parent = ``) => {
  let name = `image_commands`

  App.make_opts({
    name,
    show,
    parent,
    setup: () => {
      App.bind_button({
        what: `${name}_opts_rotate_clockwise`,
        func: () => {
          App.image_rotate(`clockwise`)
        },
        icon: App.icon(`clockwise`),
      })

      App.bind_button({
        what: `${name}_opts_rotate_counterclockwise`,
        func: () => {
          App.image_rotate(`counterclockwise`)
        },
        icon: App.icon(`counterclockwise`),
      })
    },
  })
}

App.setup_video_speed_opts = (show = false, parent = ``) => {
  let name = `video_speed`
  let title = (App.playback_titles && App.playback_titles.speed) || `Speed`

  App.make_opts({
    name,
    show,
    parent,
    title,
    setup: () => {
      App.bind_button({
        what: `${name}_opts_faster`,
        func: () => {
          App.video_faster()
        },
        close: false,
        icon: App.icon(`up`),
      })

      App.bind_button({
        what: `${name}_opts_slower`,
        func: () => {
          App.video_slower()
        },
        close: false,
        icon: App.icon(`down`),
      })

      App.bind_button({
        what: `${name}_opts_reset`,
        func: () => {
          App.video_speed_reset()
        },
        close: false,
        icon: App.icon(`reset`),
      })
    },
  })
}

App.setup_video_pitch_opts = (show = false, parent = ``) => {
  let name = `video_pitch`
  let title = (App.playback_titles && App.playback_titles.pitch) || `Pitch`

  App.make_opts({
    name,
    show,
    parent,
    title,
    setup: () => {
      App.bind_button({
        what: `${name}_opts_up`,
        func: () => {
          App.video_pitch_up()
        },
        close: false,
        icon: App.icon(`up`),
      })

      App.bind_button({
        what: `${name}_opts_down`,
        func: () => {
          App.video_pitch_down()
        },
        close: false,
        icon: App.icon(`down`),
      })

      App.bind_button({
        what: `${name}_opts_reset`,
        func: () => {
          App.video_pitch_reset()
        },
        close: false,
        icon: App.icon(`reset`),
      })
    },
  })
}

App.setup_video_fade_opts = (show = false, parent = ``) => {
  let name = `video_fade`

  App.make_opts({
    name,
    show,
    parent,
    title: `Fade`,
    setup: () => {
      App.bind_button({
        what: `${name}_opts_in`,
        func: () => {
          App.video_fade_in()
        },
        icon: App.icon(`fade_in`),
      })

      App.bind_button({
        what: `${name}_opts_out`,
        func: () => {
          App.video_fade_out()
        },
        icon: App.icon(`fade_out`),
      })
    },
  })
}

App.setup_video_reverb_opts = (show = false, parent = ``) => {
  let name = `video_reverb`

  App.make_opts({
    name,
    show,
    parent,
    title: `Reverb`,
    setup: () => {
      App.bind_button({
        what: `${name}_opts_low`,
        func: () => {
          App.video_reverb_toggle(`low`)
        },
        close: false,
        icon: App.icon(`reverb_low`),
      })

      App.bind_button({
        what: `${name}_opts_mid`,
        func: () => {
          App.video_reverb_toggle(`mid`)
        },
        close: false,
        icon: App.icon(`reverb_mid`),
      })

      App.bind_button({
        what: `${name}_opts_high`,
        func: () => {
          App.video_reverb_toggle(`high`)
        },
        close: false,
        icon: App.icon(`reverb_high`),
      })
    },
  })
}

App.setup_video_bass_opts = (show = false, parent = ``) => {
  let name = `video_bass`

  App.make_opts({
    name,
    show,
    parent,
    title: `Bass`,
    setup: () => {
      App.bind_button({
        what: `${name}_opts_boost`,
        func: () => {
          App.video_eq_toggle(`bass`, `boost`)
        },
        close: false,
        icon: App.icon(`boost`),
      })

      App.bind_button({
        what: `${name}_opts_cut`,
        func: () => {
          App.video_eq_toggle(`bass`, `cut`)
        },
        close: false,
        icon: App.icon(`cut`),
      })
    },
  })
}

App.setup_video_treble_opts = (show = false, parent = ``) => {
  let name = `video_treble`

  App.make_opts({
    name,
    show,
    parent,
    title: `Treble`,
    setup: () => {
      App.bind_button({
        what: `${name}_opts_boost`,
        func: () => {
          App.video_eq_toggle(`treble`, `boost`)
        },
        close: false,
        icon: App.icon(`boost`),
      })

      App.bind_button({
        what: `${name}_opts_cut`,
        func: () => {
          App.video_eq_toggle(`treble`, `cut`)
        },
        close: false,
        icon: App.icon(`cut`),
      })
    },
  })
}

App.setup_video_more_opts = (show = false, parent = ``) => {
  let name = `video_more`

  App.make_opts({
    name,
    show,
    parent,
    title: `More`,
    setup: () => {
      App.bind_button({
        what: `${name}_opts_copy_url`,
        func: () => {
          App.copy_effects_url(false)
        },
        icon: App.icon(`links`),
      })

      App.bind_button({
        what: `${name}_opts_time`,
        func: () => {
          App.copy_effects_url(true)
        },
        icon: App.icon(`timestamp`),
      })

      App.bind_button({
        what: `${name}_opts_react`,
        func: () => {
          App.share_effects_reaction()
        },
        icon: App.icon(`reactions`),
      })

      App.bind_button({
        what: `${name}_opts_download`,
        func: () => {
          App.download_effects_audio()
        },
        icon: App.icon(`download`),
      })

      App.bind_button({
        what: `${name}_opts_reset_all`,
        func: () => {
          App.video_reset_effects()
        },
        icon: App.icon(`reset`),
      })
    },
  })
}

App.setup_zip_file_opts = (show = false, parent = ``) => {
  let name = `zip_file`

  App.make_opts({
    name,
    show,
    parent,
    setup: () => {
      App.bind_button({
        what: `${name}_opts_list`,
        func: () => {
          App.list_zip()
        },
        icon: App.icon(`read`),
      })

      App.bind_button({
        what: `${name}_opts_download`,
        func: () => {
          App.download_file(false, true)
        },
        icon: App.icon(`download`),
      })
    },
  })
}

App.show_video_speed_menu = () => {
  App.setup_video_speed_opts(true, `video_commands`)
  App.sync_playback_titles()
}

App.show_video_pitch_menu = () => {
  App.setup_video_pitch_opts(true, `video_commands`)
  App.sync_playback_titles()
}

App.show_video_fade_menu = () => {
  App.setup_video_fade_opts(true, `video_commands`)
}

App.show_video_reverb_menu = () => {
  App.setup_video_reverb_opts(true, `video_commands`)
  App.sync_video_reverb_menu()
}

App.show_video_bass_menu = () => {
  App.setup_video_bass_opts(true, `video_commands`)
  App.sync_video_eq_menu(`bass`)
}

App.show_video_treble_menu = () => {
  App.setup_video_treble_opts(true, `video_commands`)
  App.sync_video_eq_menu(`treble`)
}

App.show_video_more_menu = () => {
  App.setup_video_more_opts(true, `video_commands`)
}