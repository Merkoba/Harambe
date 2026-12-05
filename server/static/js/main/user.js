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
    let send_vtype = is_password ? `string` : vtype

    if (send_vtype === `number`) {
      let raw = String(value).trim()

      if (!raw) {
        return
      }

      if (!/^\d+$/.test(raw)) {
        App.popmsg(`Enter a valid number (0 for default)`)
        return
      }

      value = parseInt(raw, 10)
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
      callback(what, value, send_vtype)
    }
    else {
      App.mod_user(what, value, send_vtype)
    }
  }

  let name = what.split(`_`).join(` `)
  let max = App.user_mod_max(what)
  let placeholder = `Type the new ${name}`

  if (vtype === `number`) {
    placeholder = `Type the new ${name} (0 for default)`
  }
  else if (what === `mark`) {
    placeholder = `Type the new mark (empty to clear)`
  }

  let prompt_args = {
    value: o_value,
    placeholder,
    max,
    password: vtype === `password`,
    clean: vtype !== `password`,
    callback: (value_1) => {
      if (!repeat) {
        send(value_1)
        return
      }

      if (!value_1) {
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

App.prompt_current_password = (callback) => {
  App.prompt_text({
    placeholder: `Type your current password`,
    max: App.max_password_length,
    password: true,
    callback: (current_password) => {
      if (!current_password) {
        return
      }

      callback(current_password)
    },
  })
}

App.edit_password = () => {
  App.prompt_current_password((current_password) => {
    App.user_mod_input(`password`, ``, `password`, (what, value, vtype) => {
      App.do_user_edit(what, value, vtype, `Password`, null, {
        current_password,
      })
    })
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

  if (response.redirected) {
    App.location(response.url)
    return
  }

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

App.show_otp_settings = () => {
  let created = App.msg_otp !== undefined

  if (!created) {
    App.make_msg(`otp`, `OTP & Recovery`)
    App.otp_current_secret = ``
    App.otp_current_codes = []
    App.otp_backup_remaining = 0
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

App.render_otp_manage = () => {
  let status_text = DOM.el(`#otp_status_text`)
  let enable_btn = DOM.el(`#otp_enable_btn`)
  let disable_btn = DOM.el(`#otp_disable_btn`)
  let backup_status = DOM.el(`#otp_backup_status`)
  let backup_hint = DOM.el(`#otp_backup_hint`)
  let regen_btn = DOM.el(`#otp_regen_btn`)
  let clear_btn = DOM.el(`#otp_clear_btn`)
  let remaining = App.otp_backup_remaining || 0

  if (status_text) {
    status_text.textContent = App.otp_enabled
      ? `Two-factor authentication is enabled.`
      : `Two-factor authentication is off.`
  }

  if (enable_btn) {
    if (App.otp_enabled) {
      DOM.hide(enable_btn)
    }
    else {
      DOM.show(enable_btn)
    }
  }

  if (disable_btn) {
    if (App.otp_enabled) {
      DOM.show(disable_btn)
    }
    else {
      DOM.hide(disable_btn)
    }
  }

  if (backup_status) {
    if (remaining > 0) {
      let label = App.singplural(`backup code`, remaining)
      backup_status.textContent = `${remaining} unused ${label} remaining.`
    }
    else {
      backup_status.textContent = `No backup codes set up.`
    }
  }

  if (backup_hint) {
    backup_hint.textContent = App.is_admin
      ? `One-time codes work as OTP login fallback. Password recovery is disabled for admins.`
      : `One-time codes work for password recovery and OTP login fallback.`
  }

  if (regen_btn) {
    regen_btn.textContent = remaining > 0 ? `New Codes` : `Generate Codes`
  }

  if (clear_btn) {
    if (!App.otp_enabled && (remaining > 0)) {
      DOM.show(clear_btn)
    }
    else {
      DOM.hide(clear_btn)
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

  DOM.ev(`#otp_enable_btn`, `click`, () => {
    App.prompt_current_password((current_password) => {
      App.start_otp_setup(current_password)
    })
  })

  DOM.ev(`#otp_setup_back_btn`, `click`, () => {
    App.otp_current_secret = ``
    App.render_otp_manage()
    App.set_otp_view(`manage`)
  })

  DOM.ev(`#otp_confirm_btn`, `click`, () => {
    App.confirm_otp_setup()
  })

  DOM.ev(`#otp_regen_btn`, `click`, () => {
    if ((App.otp_backup_remaining || 0) > 0) {
      App.confirmbox({
        message: `Generate new backup codes?\nYour previous unused codes will stop working`,
        callback_yes: () => {
          App.prompt_current_password((current_password) => {
            App.regenerate_otp_codes(current_password)
          })
        },
        question: false,
      })

      return
    }

    App.prompt_current_password((current_password) => {
      App.regenerate_otp_codes(current_password)
    })
  })

  DOM.ev(`#otp_clear_btn`, `click`, () => {
    App.confirmbox({
      message: `Clear all backup codes?\nYou will not be able to recover your password with them`,
      callback_yes: () => {
        App.prompt_current_password((current_password) => {
          App.clear_otp_codes(current_password)
        })
      },
      question: false,
    })
  })

  DOM.ev(`#otp_disable_btn`, `click`, () => {
    let msg = (App.otp_backup_remaining || 0) > 0
      ? `Disable two-factor authentication?\nYour backup codes will be kept`
      : `Disable two-factor authentication for your account?`

    App.confirmbox({
      message: msg,
      callback_yes: () => {
        App.prompt_current_password((current_password) => {
          App.disable_otp(current_password)
        })
      },
      question: false,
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
    a.download = `backup-codes.txt`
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
  App.otp_backup_remaining = parseInt(data.backup_remaining, 10) || 0
  App.render_otp_manage()
  App.set_otp_view(`manage`)
}

App.start_otp_setup = async (current_password) => {
  App.set_otp_view(`loading`)

  let response

  try {
    response = await fetch(`/otp/setup`, {
      method: `POST`,
      headers: {
        "Content-Type": `application/json`,
      },
      body: JSON.stringify({current_password}),
    })
  }
  catch (err) {
    App.set_otp_view(`manage`)
    App.popmsg(`Could not start OTP setup`)
    return
  }

  if (!response.ok) {
    App.set_otp_view(`manage`)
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
  App.otp_backup_remaining = parseInt(data.backup_remaining, 10) || 0

  let codes = data.backup_codes || []

  if (codes.length) {
    App.show_otp_backup_codes(codes)
  }
  else {
    App.render_otp_manage()
    App.set_otp_view(`manage`)
    App.popmsg(`Two-factor authentication enabled. Your existing backup codes remain valid.`)
  }
}

App.regenerate_otp_codes = async (current_password) => {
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
      body: JSON.stringify({current_password}),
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
  let codes = data.backup_codes || []
  App.otp_backup_remaining = parseInt(data.backup_remaining, 10) || codes.length
  App.show_otp_backup_codes(codes)
}

App.clear_otp_codes = async (current_password) => {
  if (App.otp_busy) {
    return
  }

  App.otp_busy = true
  let response

  try {
    response = await fetch(`/otp/backup_codes/clear`, {
      method: `POST`,
      headers: {
        "Content-Type": `application/json`,
      },
      body: JSON.stringify({current_password}),
    })
  }
  catch (err) {
    App.otp_busy = false
    App.popmsg(`Could not clear backup codes`)
    return
  }

  App.otp_busy = false

  if (!response.ok) {
    App.feedback(response)
    return
  }

  App.otp_backup_remaining = 0
  App.otp_current_codes = []
  App.render_otp_manage()
  App.set_otp_view(`manage`)
  App.popmsg(`Backup codes cleared`)
}

App.disable_otp = async (current_password) => {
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
      body: JSON.stringify({current_password}),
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

  let data = await App.json(response)
  App.otp_enabled = false
  App.otp_backup_remaining = parseInt(data.backup_remaining, 10) || 0
  App.otp_current_codes = []
  App.render_otp_manage()
  App.set_otp_view(`manage`)
  App.popmsg(`Two-factor authentication disabled`)
}

App.show_otp_backup_codes = (codes) => {
  App.otp_current_codes = codes
  let save_note = DOM.el(`#otp_backup_save_note`)

  if (save_note) {
    save_note.textContent = App.is_admin
      ? `Save these one-time backup codes somewhere safe. They work for login if you lose your authenticator app.`
      : `Save these one-time backup codes somewhere safe. They work for password recovery and for login if you lose your authenticator app.`
  }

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