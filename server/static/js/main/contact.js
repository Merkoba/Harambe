App.init = () => {
  let form = DOM.el(`#form`)
  let message_el = DOM.el(`#message`)
  let subject = DOM.el(`#subject`)
  let body = DOM.el(`#body`)
  let counter = DOM.el(`#body_count`)
  let submit_btn = DOM.el(`#submit_btn`)
  let copy_email_btn = DOM.el(`#copy_email_btn`)

  function show_error(text, focus_el = null) {
    App.popmsg(text, () => {
      if (focus_el) {
        focus_el.focus()
      }
    })
  }

  function clear_error() {
    if (message_el) {
      DOM.hide(message_el)
    }
  }

  let captcha = App.setup_captcha({
    container: DOM.el(`#captcha_box`),
    form,
    submit_btn,
    on_error: show_error,
    on_clear_error: clear_error,
  })

  function update_counter() {
    if (!body || !counter) {
      return
    }

    let max = counter.dataset.max || `0`
    counter.textContent = `${body.value.length} / ${max}`
  }

  if (copy_email_btn) {
    let copy_timer = null

    DOM.ev(copy_email_btn, `click`, () => {
      let email = copy_email_btn.dataset.email || ``

      if (!email) {
        return
      }

      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(email).then(() => {
          copy_email_btn.textContent = `Copied`

          if (copy_timer) {
            clearTimeout(copy_timer)
          }

          copy_timer = setTimeout(() => {
            copy_email_btn.textContent = `Copy`
            copy_timer = null
          }, 1500)
        }).catch(() => {
          App.popmsg(`Could not copy email address`)
        })
      }
      else {
        let email_link = DOM.el(`#contact_email_link`)

        if (email_link) {
          App.select_all(email_link)
        }
      }
    })
  }

  if (body) {
    DOM.ev(body, `input`, update_counter)
    update_counter()
  }

  if (form) {
    form.setAttribute(`novalidate`, ``)

    DOM.ev(form, `submit`, (e) => {
      let subj = subject ? subject.value.trim() : ``
      let text = body ? body.value.trim() : ``
      let min_body = counter ? parseInt(counter.dataset.min || `1`, 10) : 1
      let max_body = counter ? parseInt(counter.dataset.max || `5000`, 10) : 5000

      if (subj.length < 3) {
        e.preventDefault()
        show_error(`Subject must be at least 3 characters`, subject)
        return
      }

      if (text.length < min_body) {
        e.preventDefault()
        show_error(`Message must be at least ${min_body} characters`, body)
        return
      }

      if (text.length > max_body) {
        e.preventDefault()
        show_error(`Message must be at most ${max_body} characters`, body)
        return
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

  if (!App.is_touch()) {
    if (subject && !subject.value) {
      subject.focus()
    }
    else if (body && !body.value) {
      body.focus()
    }
  }
}

