App.init = () => {
  let form = DOM.el(`#form`)
  let message_el = DOM.el(`#message`)
  let code_input = DOM.el(`#code`)
  let username_input = DOM.el(`#username`)
  let password_input = DOM.el(`#password`)
  let password_2_input = DOM.el(`#password_2`)
  let solution_input = DOM.el(`#solution`)
  let username_hint = DOM.el(`#username_hint`)
  let password_hint = DOM.el(`#password_hint`)
  let caps_hint = DOM.el(`#caps_hint`)
  let submit_btn = DOM.el(`.submit_btn`)
  let toggle_btns = DOM.els(`.toggle_pw`)
  let is_register = Boolean(password_2_input)
  let username_re = /^[A-Za-z0-9]+$/
  let int_re = /^-?\d+$/

  if (submit_btn && !submit_btn.dataset.label) {
    submit_btn.dataset.label = submit_btn.textContent
  }

  function show_error(text, focus_el = null) {
    if (message_el) {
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
      username_input.classList.remove(`input_invalid`, `input_valid`)

      if (username_hint) {
        username_hint.textContent = `Letters and numbers only (A–Z, 0–9)`
        username_hint.classList.remove(`hint_error`, `hint_ok`)
      }

      return false
    }

    if (!username_re.test(val)) {
      username_input.classList.add(`input_invalid`)
      username_input.classList.remove(`input_valid`)

      if (username_hint) {
        username_hint.textContent = `Use only English letters (A–Z) and numbers (0–9)`
        username_hint.classList.add(`hint_error`)
        username_hint.classList.remove(`hint_ok`)
      }

      return false
    }

    username_input.classList.remove(`input_invalid`)
    username_input.classList.add(`input_valid`)

    if (username_hint) {
      username_hint.textContent = `Looks good`
      username_hint.classList.remove(`hint_error`)
      username_hint.classList.add(`hint_ok`)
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
      password_2_input.classList.remove(`input_invalid`, `input_valid`)

      if (password_hint) {
        password_hint.textContent = ``
        password_hint.classList.remove(`hint_error`, `hint_ok`)
        DOM.hide(password_hint)
      }

      return false
    }

    if (pw1 !== pw2) {
      password_2_input.classList.add(`input_invalid`)
      password_2_input.classList.remove(`input_valid`)

      if (password_hint) {
        password_hint.textContent = `Passwords do not match`
        password_hint.classList.add(`hint_error`)
        password_hint.classList.remove(`hint_ok`)
        DOM.show(password_hint)
      }

      return false
    }

    if (pw1.length < min_len) {
      password_2_input.classList.add(`input_invalid`)
      password_2_input.classList.remove(`input_valid`)

      if (password_hint) {
        password_hint.textContent = `Password must be at least ${min_len} characters`
        password_hint.classList.add(`hint_error`)
        password_hint.classList.remove(`hint_ok`)
        DOM.show(password_hint)
      }

      return false
    }

    password_input.classList.remove(`input_invalid`)
    password_2_input.classList.remove(`input_invalid`)
    password_2_input.classList.add(`input_valid`)

    if (password_hint) {
      password_hint.textContent = `Passwords match`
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

  if (form) {
    form.setAttribute(`novalidate`, ``)

    DOM.ev(form, `submit`, (e) => {
      if (code_input && !code_input.value.trim()) {
        e.preventDefault()
        show_error(`Please enter the registration invite code.`, code_input)
        return
      }

      if (username_input) {
        let uname = username_input.value.trim()

        if (!uname) {
          e.preventDefault()
          show_error(`Please enter your username.`, username_input)
          return
        }

        if (is_register && !check_username()) {
          e.preventDefault()
          show_error(`Username can only contain letters (A–Z) and numbers (0–9).`, username_input)
          return
        }
      }

      if (password_input) {
        let pw = password_input.value
        let min_len = parseInt(password_input.getAttribute(`minlength`) || `3`, 10)

        if (!pw) {
          e.preventDefault()
          show_error(`Please enter your password.`, password_input)
          return
        }

        if (is_register && (pw.length < min_len)) {
          e.preventDefault()
          show_error(`Password must be at least ${min_len} characters.`, password_input)
          return
        }
      }

      if (password_2_input) {
        if (!password_2_input.value) {
          e.preventDefault()
          show_error(`Please confirm your password.`, password_2_input)
          return
        }

        if (!check_passwords()) {
          e.preventDefault()
          show_error(`Passwords do not match.`, password_2_input)
          return
        }
      }

      if (solution_input) {
        let sol = solution_input.value.trim()

        if (!sol) {
          e.preventDefault()
          show_error(`Please solve the math check.`, solution_input)
          return
        }

        if (!int_re.test(sol)) {
          e.preventDefault()
          show_error(`Please enter a whole number for the math check.`, solution_input)
          return
        }
      }

      clear_error()

      if (submit_btn) {
        submit_btn.disabled = true

        if (submit_btn.dataset.busy) {
          submit_btn.textContent = submit_btn.dataset.busy
        }
      }
    })
  }

  DOM.ev(window, `pageshow`, (e) => {
    if (e.persisted && submit_btn) {
      submit_btn.disabled = false

      if (submit_btn.dataset.label) {
        submit_btn.textContent = submit_btn.dataset.label
      }
    }
  })

  // Focus the first empty required field
  let focus_order = [
    code_input,
    username_input,
    password_input,
    password_2_input,
    solution_input,
  ]

  for (let input of focus_order) {
    if (input && !input.value.trim()) {
      input.focus()
      return
    }
  }

  if (solution_input) {
    solution_input.focus()
  }
}
