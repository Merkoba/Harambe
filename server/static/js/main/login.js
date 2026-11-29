App.init = () => {
  let form = DOM.el(`#form`)
  let message_el = DOM.el(`#message`)
  let code_input = DOM.el(`#code`)
  let otp_code_input = DOM.el(`#otp_code`)
  let username_input = DOM.el(`#username`)
  let password_input = DOM.el(`#password`)
  let password_2_input = DOM.el(`#password_2`)
  let username_hint = DOM.el(`#username_hint`)
  let password_hint = DOM.el(`#password_hint`)
  let caps_hint = DOM.el(`#caps_hint`)
  let submit_btn = DOM.el(`.submit_btn`)
  let toggle_btns = DOM.els(`.toggle_pw`)
  let is_register = App.mode === `register`
  let is_new_password = Boolean(password_2_input)
  let username_re = /^[A-Za-z0-9]+$/

  if (submit_btn && !submit_btn.dataset.label) {
    submit_btn.dataset.label = submit_btn.textContent
  }

  function show_error(text, focus_el = null) {
    if (message_el) {
      message_el.classList.remove(`message_ok`)
      message_el.textContent = text
      DOM.show(message_el)
    }

    if (focus_el) {
      focus_el.classList.add(`input_invalid`)
      focus_el.focus()
    }
  }

  function clear_error() {
    if (message_el) {
      message_el.classList.remove(`message_ok`)
      message_el.textContent = ``
      DOM.hide(message_el)
    }
  }

  function update_caps_state(e) {
    if (!caps_hint || !e || (typeof e.getModifierState !== `function`)) {
      return
    }

    if (e.getModifierState(`CapsLock`)) {
      DOM.show(caps_hint)
    }
    else {
      DOM.hide(caps_hint)
    }
  }

  function check_username() {
    if (!username_input || !is_register) {
      return true
    }

    let val = username_input.value.trim()

    if (!val) {
      username_input.classList.remove(`input_invalid`)

      if (username_hint) {
        username_hint.textContent = `Letters & numbers`
        username_hint.classList.remove(`hint_error`, `hint_ok`)
      }

      return false
    }

    if (!username_re.test(val)) {
      username_input.classList.add(`input_invalid`)

      if (username_hint) {
        username_hint.textContent = `Letters & numbers only`
        username_hint.classList.add(`hint_error`)
        username_hint.classList.remove(`hint_ok`)
      }

      return false
    }

    username_input.classList.remove(`input_invalid`)

    if (username_hint) {
      username_hint.textContent = `Letters & numbers`
      username_hint.classList.remove(`hint_error`, `hint_ok`)
    }

    return true
  }

  function check_passwords() {
    if (!password_input || !password_2_input) {
      return true
    }

    let min_len = parseInt(password_input.getAttribute(`minlength`) || `3`, 10)
    let pw1 = password_input.value
    let pw2 = password_2_input.value

    if (!pw2) {
      password_2_input.classList.remove(`input_invalid`)

      if (password_hint) {
        password_hint.textContent = ``
        password_hint.classList.remove(`hint_error`, `hint_ok`)
        DOM.hide(password_hint)
      }

      return false
    }

    if (pw1 !== pw2) {
      password_2_input.classList.add(`input_invalid`)

      if (password_hint) {
        password_hint.textContent = `Mismatch`
        password_hint.classList.add(`hint_error`)
        password_hint.classList.remove(`hint_ok`)
        DOM.show(password_hint)
      }

      return false
    }

    if (pw1.length < min_len) {
      password_2_input.classList.add(`input_invalid`)

      if (password_hint) {
        password_hint.textContent = `Too short`
        password_hint.classList.add(`hint_error`)
        password_hint.classList.remove(`hint_ok`)
        DOM.show(password_hint)
      }

      return false
    }

    password_input.classList.remove(`input_invalid`)
    password_2_input.classList.remove(`input_invalid`)

    if (password_hint) {
      password_hint.textContent = `Match`
      password_hint.classList.remove(`hint_error`)
      password_hint.classList.add(`hint_ok`)
      DOM.show(password_hint)
    }

    return true
  }

  for (let btn of toggle_btns) {
    DOM.ev(btn, `click`, () => {
      let target_id = btn.dataset.target
      let target = target_id ? DOM.el(`#${target_id}`) : null

      if (!target) {
        return
      }

      let showing = target.type === `text`
      target.type = showing ? `password` : `text`
      btn.textContent = showing ? `Show` : `Hide`
      btn.setAttribute(`aria-pressed`, showing ? `false` : `true`)
      btn.setAttribute(`aria-label`, showing ? `Show password` : `Hide password`)
      target.focus()
    })
  }

  for (let pw_field of [password_input, password_2_input]) {
    if (!pw_field) {
      continue
    }

    DOM.ev(pw_field, `keydown`, update_caps_state)
    DOM.ev(pw_field, `keyup`, update_caps_state)

    DOM.ev(pw_field, `blur`, () => {
      if (caps_hint) {
        DOM.hide(caps_hint)
      }
    })
  }

  for (let field of DOM.els(`#form input`)) {
    DOM.ev(field, `input`, () => {
      field.classList.remove(`input_invalid`)
    })
  }

  if (username_input && is_register) {
    DOM.ev(username_input, `input`, check_username)

    if (username_input.value.trim()) {
      check_username()
    }
  }

  if (password_input && password_2_input) {
    DOM.ev(password_input, `input`, check_passwords)
    DOM.ev(password_2_input, `input`, check_passwords)
  }

  let captcha = App.setup_captcha({
    container: DOM.el(`#captcha_field`),
    form,
    submit_btn,
    on_error: show_error,
    on_clear_error: clear_error,
  })

  if (form) {
    form.setAttribute(`novalidate`, ``)

    DOM.ev(form, `submit`, (e) => {
      if (code_input && !code_input.value.trim()) {
        e.preventDefault()
        show_error(`Missing code`, code_input)
        return
      }

      if (username_input) {
        let uname = username_input.value.trim()

        if (!uname) {
          e.preventDefault()
          show_error(`Missing username`, username_input)
          return
        }

        if (is_register && !check_username()) {
          e.preventDefault()
          show_error(`Username must use letters and numbers only`, username_input)
          return
        }
      }

      if (otp_code_input && !otp_code_input.value.trim()) {
        e.preventDefault()
        let msg = App.mode === `recover` ? `Missing backup code` : `Missing authentication code`
        show_error(msg, otp_code_input)
        return
      }

      if (password_input) {
        let pw = password_input.value
        let min_len = parseInt(password_input.getAttribute(`minlength`) || `3`, 10)

        if (!pw) {
          e.preventDefault()
          show_error(`Missing password`, password_input)
          return
        }

        if (is_new_password && (pw.length < min_len)) {
          e.preventDefault()
          show_error(`Password must be at least ${min_len} characters`, password_input)
          return
        }
      }

      if (password_2_input) {
        if (!password_2_input.value) {
          e.preventDefault()
          show_error(`Repeat your password`, password_2_input)
          return
        }

        if (!check_passwords()) {
          e.preventDefault()
          show_error(`Passwords do not match`, password_2_input)
          return
        }
      }

      if (captcha.is_loading()) {
        e.preventDefault()
        return
      }

      if (captcha.is_required() && !captcha.is_loaded()) {
        e.preventDefault()
        captcha.request_for_submit()
        return
      }

      if (!captcha.validate()) {
        e.preventDefault()
        return
      }

      clear_error()
      captcha.set_submit_busy(submit_btn ? submit_btn.dataset.busy : ``)
    })
  }

  DOM.ev(window, `pageshow`, (e) => {
    if (e.persisted) {
      captcha.reset()
    }
  })

  // Focus the first empty required field on desktop
  if (!App.is_touch()) {
    let focus_order = [
      code_input,
      username_input,
      otp_code_input,
      password_input,
      password_2_input,
    ]

    for (let input of focus_order) {
      if (input && !input.value.trim()) {
        input.focus()
        return
      }
    }
  }
}
