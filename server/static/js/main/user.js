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

App.update_otp_setting_label = () => {
  let btn = DOM.el(`#settings_edit_otp`)

  if (!btn) {
    return
  }

  btn.textContent = App.otp_enabled ? `Two-Factor (On)` : `Two-Factor Auth`
}

App.show_otp_settings = () => {
  let created = App.msg_otp !== undefined

  if (!created) {
    App.make_msg(`otp`, `Two-Factor Auth`)
    App.otp_current_secret = ``
    App.otp_current_codes = []
    App.otp_busy = false
    App.setup_otp_modal_events()
  }

  App.msg_otp.show()
  App.load_otp_modal()
}

App.set_otp_view = (which) => {
  let views = {
    loading: DOM.el(`#otp_loading`),
    setup: DOM.el(`#otp_setup_section`),
    manage: DOM.el(`#otp_manage_section`),
    backup: DOM.el(`#otp_backup_section`),
  }

  for (let [key, el] of Object.entries(views)) {
    if (!el) {
      continue
    }

    if (key === which) {
      DOM.show(el)
    }
    else {
      DOM.hide(el)
    }
  }
}

App.setup_otp_modal_events = () => {
  DOM.ev(`#otp_copy_secret`, `click`, () => {
    if (!App.otp_current_secret) {
      return
    }

    App.copy_to_clipboard(App.otp_current_secret).then(() => {
      App.popmsg(`Secret key copied`)
    }).catch(() => {
      App.popmsg(`Could not copy secret key`)
    })
  })

  let setup_code = DOM.el(`#otp_setup_code`)

  if (setup_code) {
    DOM.ev(setup_code, `keydown`, (e) => {
      if (e.key === `Enter`) {
        e.preventDefault()
        App.confirm_otp_setup()
      }
    })
  }

  DOM.ev(`#otp_confirm_btn`, `click`, () => {
    App.confirm_otp_setup()
  })

  DOM.ev(`#otp_regen_btn`, `click`, () => {
    App.confirmbox({
      message: `Generate new backup codes? Your previous unused codes will stop working.`,
      callback_yes: () => {
        App.regenerate_otp_codes()
      },
    })
  })

  DOM.ev(`#otp_disable_btn`, `click`, () => {
    App.confirmbox({
      message: `Disable two-factor authentication for your account?`,
      callback_yes: () => {
        App.disable_otp()
      },
    })
  })

  DOM.ev(`#otp_copy_codes`, `click`, () => {
    if (!App.otp_current_codes || !App.otp_current_codes.length) {
      return
    }

    let text = App.otp_current_codes.join(`\n`)

    App.copy_to_clipboard(text).then(() => {
      App.popmsg(`Backup codes copied`)
    }).catch(() => {
      App.popmsg(`Could not copy backup codes`)
    })
  })

  DOM.ev(`#otp_download_codes`, `click`, () => {
    if (!App.otp_current_codes || !App.otp_current_codes.length) {
      return
    }

    let header = `${App.username || `account`} backup codes\n\n`
    let blob = new Blob([`${header}${App.otp_current_codes.join(`\n`)}\n`], {type: `text/plain`})
    let url = URL.createObjectURL(blob)
    let a = DOM.create(`a`)
    a.href = url
    a.download = `otp-backup-codes.txt`
    document.body.appendChild(a)
    a.click()
    a.remove()

    setTimeout(() => {
      URL.revokeObjectURL(url)
    }, 5000)
  })

  DOM.ev(`#otp_backup_done`, `click`, () => {
    App.otp_current_codes = []
    App.load_otp_modal()
  })
}

App.load_otp_modal = async () => {
  App.set_otp_view(`loading`)

  let response

  try {
    response = await fetch(`/otp/status`)
  }
  catch (err) {
    App.popmsg(`Could not load OTP settings`)
    return
  }

  if (!response.ok) {
    App.feedback(response)
    return
  }

  let data = await App.json(response)
  App.otp_enabled = Boolean(data.enabled)
  App.update_otp_setting_label()

  if (App.otp_enabled) {
    let remaining = parseInt(data.backup_remaining, 10) || 0
    let status_el = DOM.el(`#otp_backup_status`)

    if (status_el) {
      let label = App.singplural(`backup code`, remaining)
      status_el.textContent = `${remaining} unused ${label} remaining.`
    }

    App.set_otp_view(`manage`)
    return
  }

  await App.start_otp_setup()
}

App.start_otp_setup = async () => {
  App.set_otp_view(`loading`)

  let response

  try {
    response = await fetch(`/otp/setup`, {
      method: `POST`,
      headers: {
        "Content-Type": `application/json`,
      },
      body: JSON.stringify({}),
    })
  }
  catch (err) {
    App.popmsg(`Could not start OTP setup`)
    return
  }

  if (!response.ok) {
    App.feedback(response)
    return
  }

  let data = await App.json(response)
  App.otp_current_secret = data.secret || ``
  let qr_img = DOM.el(`#otp_qr`)
  let secret_el = DOM.el(`#otp_secret_text`)
  let code_input = DOM.el(`#otp_setup_code`)

  if (qr_img) {
    qr_img.src = data.qr || ``
  }

  if (secret_el) {
    secret_el.textContent = App.otp_current_secret
  }

  if (code_input) {
    code_input.value = ``
  }

  App.set_otp_view(`setup`)

  if (code_input && !App.is_touch()) {
    code_input.focus()
  }
}

App.confirm_otp_setup = async () => {
  if (App.otp_busy) {
    return
  }

  let code_input = DOM.el(`#otp_setup_code`)
  let code = code_input ? code_input.value.trim() : ``

  if (!code) {
    App.popmsg(`Enter the 6-digit code from your authenticator app`)
    return
  }

  App.otp_busy = true
  let response

  try {
    response = await fetch(`/otp/confirm`, {
      method: `POST`,
      headers: {
        "Content-Type": `application/json`,
      },
      body: JSON.stringify({code}),
    })
  }
  catch (err) {
    App.otp_busy = false
    App.popmsg(`Could not enable OTP`)
    return
  }

  App.otp_busy = false

  if (!response.ok) {
    App.feedback(response)
    return
  }

  let data = await App.json(response)
  App.otp_enabled = true
  App.otp_current_secret = ``
  App.update_otp_setting_label()
  App.show_otp_backup_codes(data.backup_codes || [])
}

App.regenerate_otp_codes = async () => {
  if (App.otp_busy) {
    return
  }

  App.otp_busy = true
  let response

  try {
    response = await fetch(`/otp/backup_codes`, {
      method: `POST`,
      headers: {
        "Content-Type": `application/json`,
      },
      body: JSON.stringify({}),
    })
  }
  catch (err) {
    App.otp_busy = false
    App.popmsg(`Could not generate backup codes`)
    return
  }

  App.otp_busy = false

  if (!response.ok) {
    App.feedback(response)
    return
  }

  let data = await App.json(response)
  App.show_otp_backup_codes(data.backup_codes || [])
}

App.disable_otp = async () => {
  if (App.otp_busy) {
    return
  }

  App.otp_busy = true
  let response

  try {
    response = await fetch(`/otp/disable`, {
      method: `POST`,
      headers: {
        "Content-Type": `application/json`,
      },
      body: JSON.stringify({}),
    })
  }
  catch (err) {
    App.otp_busy = false
    App.popmsg(`Could not disable OTP`)
    return
  }

  App.otp_busy = false

  if (!response.ok) {
    App.feedback(response)
    return
  }

  App.otp_enabled = false
  App.otp_current_codes = []
  App.update_otp_setting_label()

  App.popmsg(`Two-factor authentication disabled`, () => {
    if (App.msg_otp && App.msg_otp.is_open()) {
      App.msg_otp.close()
    }
  })
}

App.show_otp_backup_codes = (codes) => {
  App.otp_current_codes = codes
  let list_el = DOM.el(`#otp_backup_list`)

  if (list_el) {
    list_el.innerHTML = ``

    for (let code of codes) {
      let item = DOM.create(`div`, `otp_backup_code`)
      item.textContent = code
      list_el.appendChild(item)
    }
  }

  App.set_otp_view(`backup`)
}