App.init = () => {
  let uname = DOM.el(`#username`)

  if (uname && !App.is_touch()) {
    uname.focus()
  }

  let del = DOM.el(`#delete`)

  if (del) {
    DOM.ev(del, `click`, () => {
      App.setup_user_delete_opts(true)
    })
  }

  DOM.ev(document, `click`, (e) => {
    if (e.target.closest(`.checkbox`)) {
      if (e.target.tagName === `INPUT`) {
        return
      }

      let c = e.target.closest(`.checkbox`)
      let cb = DOM.el(`input[type="checkbox"]`, c)

      if (cb) {
        cb.checked = !cb.checked
      }
    }
  })

  let menu = DOM.el(`#menu`)

  if (menu) {
    DOM.ev(menu, `click`, () => {
      App.setup_menu_opts(true)
    })
  }
}

// Open the Delete submenu for the edited user (posts, reactions, or full user deletion).
App.setup_user_delete_opts = (show = false) => {
  let name = `user_delete`
  let safe_username = App.safe_html(App.user.username)

  App.make_opts({
    name,
    show,
    title: `Delete`,
    setup: () => {
      App.bind_button({
        what: `${name}_opts_posts`,
        func: () => {
          App.confirmbox({
            message: `Delete all posts by ${safe_username}`,
            callback_yes: () => {
              App.delete_user_posts()
            },
          })
        },
        icon: App.icon(`posts`),
        title: `Delete all posts made by this user`,
      })

      App.bind_button({
        what: `${name}_opts_reactions`,
        func: () => {
          App.confirmbox({
            message: `Delete all reactions by ${safe_username}`,
            callback_yes: () => {
              App.delete_user_reactions()
            },
          })
        },
        icon: App.icon(`reactions`),
        title: `Delete all reactions made by this user`,
      })

      App.bind_button({
        what: `${name}_opts_user`,
        func: () => {
          App.confirmbox({
            message: `Delete user ${safe_username}`,
            callback_yes: () => {
              App.delete_user()
            },
          })
        },
        icon: App.icon(`delete`),
        title: `Delete this user and all their posts and reactions`,
      })
    },
  })
}

App.delete_user_posts = async () => {
  let response = await fetch(`/delete_user_posts`, {
    method: `POST`,
    headers: {
      "Content-Type": `application/json`,
    },
    body: JSON.stringify({user_id: App.user.id}),
  })

  if (response.redirected) {
    App.location(response.url)
    return
  }

  if (response.ok) {
    let json = await App.json(response)
    let count = parseInt(json.deleted, 10) || 0
    let msg = count > 0 ? `Deleted ${count} ${App.singplural(`post`, count)}` : `No posts to delete`
    App.popmsg(msg)
  }
  else {
    App.feedback(response)
  }
}

App.delete_user_reactions = async () => {
  let response = await fetch(`/delete_user_reactions`, {
    method: `POST`,
    headers: {
      "Content-Type": `application/json`,
    },
    body: JSON.stringify({user_id: App.user.id}),
  })

  if (response.redirected) {
    App.location(response.url)
    return
  }

  if (response.ok) {
    let json = await App.json(response)
    let count = parseInt(json.deleted, 10) || 0
    let msg = count > 0 ? `Deleted ${count} ${App.singplural(`reaction`, count)}` : `No reactions to delete`
    App.popmsg(msg)
  }
  else {
    App.feedback(response)
  }
}

App.delete_user = async () => {
  let ids = [App.user.id]

  let response = await fetch(`/delete_users`, {
    method: `POST`,
    headers: {
      "Content-Type": `application/json`,
    },
    body: JSON.stringify({ids}),
  })

  if (response.redirected) {
    App.location(response.url)
    return
  }

  if (response.ok) {
    App.popmsg(`User deleted`, () => {
      App.location(`/admin/users`)
    })
  }
  else {
    App.feedback(response)
  }
}