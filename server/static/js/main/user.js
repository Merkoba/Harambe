App.user_mod_max = (what) => {
  if (what === `name`) {
    return App.max_name_length
  }

  if (what === `username`) {
    return App.max_username_length
  }

  if (what === `password`) {
    return App.max_password_length
  }

  if (what === `mark`) {
    return App.max_mark_length
  }

  return 0
}

App.user_mod_input = (what, o_value, vtype, callback) => {
  let repeat = false

  if (vtype === `password`) {
    repeat = true
  }

  function send(value) {
    let is_password = vtype === `password`

    if (is_password) {
      vtype = `string`
    }

    if (vtype === `number`) {
      value = parseInt(value)

      if (isNaN(value)) {
        value = 0
      }
    }
    else if (!is_password && (typeof value === `string`)) {
      value = value.trim()
    }

    let orig = (typeof o_value === `string`) && !is_password ? o_value.trim() : o_value

    if (orig && (value === orig)) {
      return
    }

    if (!value && [`name`, `username`, `password`].includes(what)) {
      return
    }

    if (callback) {
      callback(what, value, vtype)
    }
    else {
      App.mod_user(what, value, vtype)
    }
  }

  let name = what.split(`_`).join(` `)
  let max = App.user_mod_max(what)

  let prompt_args = {
    value: o_value,
    placeholder: `Type the new ${name}`,
    max,
    password: vtype === `password`,
    callback: (value_1) => {
      if (!repeat) {
        send(value_1)
        return
      }

      let prompt_args_2 = {
        placeholder: `Enter the value again`,
        max,
        password: vtype === `password`,
        callback: (value_2) => {
          if (value_1 !== value_2) {
            App.popmsg(`Values don't match`)
            return
          }

          send(value_2)
        },
      }

      App.prompt_text(prompt_args_2)
    },
  }

  App.prompt_text(prompt_args)
}

App.edit_name = () => {
  App.user_mod_input(`name`, App.user_name, `string`, (what, value, vtype) => {
    App.do_user_edit(what, value, vtype, `Name`, () => {
      App.user_name = value
      App.update_you_title()
    })
  })
}

App.edit_password = () => {
  App.prompt_text({
    placeholder: `Type your current password`,
    max: App.max_password_length,
    password: true,
    callback: (current_password) => {
      if (!current_password) {
        return
      }

      App.user_mod_input(`password`, ``, `password`, (what, value, vtype) => {
        App.do_user_edit(what, value, vtype, `Password`, null, {
          current_password,
        })
      })
    },
  })
}

App.do_user_edit = async (what, value, vtype, title, callback, extra = {}) => {
  let ids = [App.user_id]

  let response = await fetch(`/mod_user`, {
    method: `POST`,
    headers: {
      "Content-Type": `application/json`,
    },
    body: JSON.stringify({ids, what, value, vtype, ...extra}),
  })

  if (response.ok) {
    App.popmsg(`${title} updated`, () => {
      if (callback) {
        callback()
      }
    })
  }
  else {
    App.feedback(response)
  }
}