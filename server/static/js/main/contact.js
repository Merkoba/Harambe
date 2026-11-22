App.init = () => {
  let form = DOM.el(`#form`)
  let subject = DOM.el(`#subject`)
  let body = DOM.el(`#body`)
  let solution = DOM.el(`#solution`)
  let counter = DOM.el(`#body_count`)
  let submit_btn = DOM.el(`#submit_btn`)
  let copy_email_btn = DOM.el(`#copy_email_btn`)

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
    DOM.ev(form, `submit`, (e) => {
      let subj = subject ? subject.value.trim() : ``
      let text = body ? body.value.trim() : ``
      let min_body = counter ? parseInt(counter.dataset.min || `1`, 10) : 1
      let max_body = counter ? parseInt(counter.dataset.max || `5000`, 10) : 5000

      if (subj.length < 3) {
        e.preventDefault()
        App.popmsg(`Subject must be at least 3 characters`)
        return
      }

      if (text.length < min_body) {
        e.preventDefault()
        App.popmsg(`Message must be at least ${min_body} characters`)
        return
      }

      if (text.length > max_body) {
        e.preventDefault()
        App.popmsg(`Message must be at most ${max_body} characters`)
        return
      }

      if (submit_btn) {
        submit_btn.disabled = true
      }
    })
  }

  if (subject && !subject.value) {
    subject.focus()
  }
  else if (body && !body.value) {
    body.focus()
  }
  else if (solution) {
    solution.focus()
  }
}

