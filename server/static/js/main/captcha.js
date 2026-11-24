App.setup_captcha = (args = {}) => {
  let container = args.container || null
  let form = args.form || null
  let submit_btn = args.submit_btn || null
  let on_error = args.on_error || (() => {})
  let on_clear_error = args.on_clear_error || (() => {})
  let on_submit = args.on_submit || null
  let img = container ? DOM.el(`#captcha_img`, container) : null
  let key_input = container ? DOM.el(`#captcha_key`, container) : null
  let solution_input = container ? DOM.el(`#solution`, container) : null
  let refresh_btn = container ? DOM.el(`#captcha_refresh`, container) : null
  let purpose = container && container.dataset.captchaPurpose ? container.dataset.captchaPurpose : ``
  let int_re = /^-?\d+$/
  let loading = false
  let disabled_by_server = false

  if (submit_btn && !submit_btn.dataset.label) {
    submit_btn.dataset.label = submit_btn.textContent
  }

  if (refresh_btn && !refresh_btn.dataset.label) {
    refresh_btn.dataset.label = refresh_btn.textContent
  }

  function restore_submit() {
    if (!submit_btn) {
      return
    }

    submit_btn.disabled = false

    if (submit_btn.dataset.label) {
      submit_btn.textContent = submit_btn.dataset.label
    }
  }

  function set_submit_busy(text = ``) {
    if (!submit_btn) {
      return
    }

    submit_btn.disabled = true

    if (text) {
      submit_btn.textContent = text
    }
  }

  function restore_refresh() {
    if (!refresh_btn) {
      return
    }

    refresh_btn.disabled = false

    if (refresh_btn.dataset.label) {
      refresh_btn.textContent = refresh_btn.dataset.label
    }
  }

  function is_required() {
    return Boolean(container && purpose && !disabled_by_server)
  }

  function is_loaded() {
    return Boolean(is_required() && key_input && key_input.value && !DOM.is_hidden(container))
  }

  function is_loading() {
    return loading
  }

  function reset() {
    loading = false

    if (container) {
      DOM.hide(container)
    }

    if (img) {
      img.removeAttribute(`src`)
    }

    if (key_input) {
      key_input.value = ``
    }

    if (solution_input) {
      solution_input.value = ``
      solution_input.required = false
      solution_input.classList.remove(`input_invalid`)
    }

    restore_refresh()
    restore_submit()
  }

  function validate() {
    if (!is_loaded() || !solution_input) {
      return true
    }

    let sol = solution_input.value.trim()

    if (!sol) {
      on_error(`Missing captcha solution`, solution_input)
      return false
    }

    if (!int_re.test(sol)) {
      on_error(`Captcha solution must be a number`, solution_input)
      return false
    }

    return true
  }

  async function load(from_refresh = false) {
    if (loading || !is_required()) {
      return `busy`
    }

    loading = true

    if (from_refresh) {
      if (refresh_btn) {
        refresh_btn.disabled = true
        refresh_btn.textContent = `Loading...`
      }

      if (submit_btn) {
        submit_btn.disabled = true
      }
    }
    else {
      set_submit_busy(`Captcha...`)

      if (refresh_btn) {
        refresh_btn.disabled = true
      }
    }

    let response

    try {
      response = await fetch(`/captcha`, {
        method: `POST`,
        headers: {
          [`Content-Type`]: `application/json`,
        },
        body: JSON.stringify({purpose}),
      })
    }
    catch (err) {
      loading = false
      restore_refresh()
      restore_submit()
      on_error(`Could not load captcha, please try again`, null)
      return `error`
    }

    if (response.status === 429) {
      loading = false
      restore_refresh()
      restore_submit()
      on_error(`Too many requests, please wait a moment`, null)
      return `error`
    }

    if (!response.ok) {
      loading = false
      restore_refresh()
      restore_submit()
      on_error(`Could not load captcha, please try again`, null)
      return `error`
    }

    let data

    try {
      data = await response.json()
    }
    catch (err) {
      loading = false
      restore_refresh()
      restore_submit()
      on_error(`Could not load captcha, please try again`, null)
      return `error`
    }

    if (data.enabled === false) {
      disabled_by_server = true
      reset()
      return `disabled`
    }

    if (!data.captcha || !data.captcha_key) {
      loading = false
      restore_refresh()
      restore_submit()
      on_error(`Could not load captcha, please try again`, null)
      return `error`
    }

    if (img) {
      img.src = `data:image/png;base64,${data.captcha}`
    }

    if (key_input) {
      key_input.value = data.captcha_key
    }

    if (solution_input) {
      solution_input.value = ``
      solution_input.required = true
      solution_input.classList.remove(`input_invalid`)
    }

    DOM.show(container)
    on_clear_error()
    loading = false
    restore_refresh()
    restore_submit()

    if (solution_input) {
      solution_input.focus()

      if (App.is_mobile && App.is_mobile()) {
        container.scrollIntoView({behavior: `smooth`, block: `center`})
      }
    }

    return `loaded`
  }

  function request_for_submit() {
    load(false).then((status) => {
      if ((status === `disabled`) && form) {
        set_submit_busy(submit_btn ? submit_btn.dataset.busy : ``)

        if (on_submit) {
          on_submit()
        }
        else {
          form.submit()
        }
      }
    })
  }

  if (refresh_btn) {
    DOM.ev(refresh_btn, `click`, () => {
      load(true)
    })
  }

  if (solution_input) {
    DOM.ev(solution_input, `input`, () => {
      solution_input.classList.remove(`input_invalid`)
    })
  }

  return {
    is_required,
    is_loaded,
    is_loading,
    validate,
    load,
    request_for_submit,
    reset,
    set_submit_busy,
    restore_submit,
  }
}
