class Promptext {
  static instance = null

  constructor(args = {}) {
    let def_args = {
      placeholder: `Enter Text`,
      max: 0,
      multi: false,
      rows: 5,
      cols: 0,
      value: ``,
      buttons: [],
      password: false,
      clean: false,
    }

    App.fill_def_args(def_args, args)

    let opts = {
      persistent: false,
      disable_content_padding: true,
    }

    let msg = Msg.factory(opts)
    let c = DOM.create(`div`)
    c.id = `prompt_container`
    let input

    if (args.multi) {
      input = DOM.create(`textarea`)
      input.rows = Math.max(args.rows || 4, 4)

      if (args.cols > 0) {
        input.cols = args.cols
      }
    }
    else {
      input = DOM.create(`input`)
      input.type = `text`

      if (args.password) {
        input.type = `password`
      }
    }

    input.id = `prompt_input`
    input.spellcheck = true
    input.placeholder = args.placeholder
    input.value = args.value

    if (args.max > 0) {
      input.maxLength = args.max
    }

    c.appendChild(input)
    let buttons = DOM.create(`div`)
    buttons.id = `prompt_buttons`
    c.appendChild(buttons)

    for (let btn of args.buttons) {
      let el = DOM.create(`div`, `prompt_button prompt_button_2`)
      el.textContent = btn.text

      DOM.ev(el, `click`, () => {
        this.button_action(btn)
      })

      DOM.ev(el, `middle_click`, (e) => {
        this.middle_button_action(btn)
      })

      buttons.appendChild(el)
    }

    let button = DOM.create(`div`, `prompt_button`)
    button.id = `prompt_submit`
    button.textContent = `Submit`
    buttons.appendChild(button)
    msg.set(c)

    // Get the clean string mode
    let cl_mode

    if (args.multi) {
      cl_mode = `multi`
    }
    else {
      cl_mode = `single`
    }

    DOM.ev(input, `input`, (e) => {
      let old_val = input.value
      let val = old_val
      let pos = input.selectionStart

      if (args.clean) {
        let cleaned = App.clean_string(val, 0, cl_mode, `none`)

        if (cleaned !== val) {
          if (pos !== null) {
            let after = val.slice(pos)

            if (cleaned.endsWith(after)) {
              pos = cleaned.length - after.length
            }
            else {
              let before = App.clean_string(val.slice(0, pos), 0, cl_mode, `none`)
              pos = Math.min(before.length, cleaned.length)
            }
          }

          val = cleaned
        }
      }

      if (args.max > 0) {
        if (val.length > args.max) {
          val = val.substring(0, args.max)

          if ((pos !== null) && (pos > args.max)) {
            pos = args.max
          }
        }
      }

      if (val !== old_val) {
        input.value = val

        if (pos !== null) {
          input.setSelectionRange(pos, pos)
        }
      }

      this.update_button()

      if (args.on_input) {
        let ans = args.on_input()

        if ((ans !== undefined) && (ans !== input.value)) {
          let cur_pos = input.selectionStart
          input.value = ans

          if (cur_pos !== null) {
            let new_pos = Math.min(cur_pos, ans.length)
            input.setSelectionRange(new_pos, new_pos)
          }
        }
      }
    })

    DOM.ev(input, `keydown`, (e) => {
      if (e.key === `Tab`) {
        e.preventDefault()
      }
    })

    DOM.ev(input, `keyup`, (e) => {
      if (e.key === `Tab`) {
        if (args.buttons.length > 0) {
          this.button_action(args.buttons[0])
        }

        e.preventDefault()
      }
    })

    DOM.ev(button, `click`, () => {
      this.submit()
    })

    DOM.ev(button, `middle_click`, (e) => {
      this.submit(true)
    })

    this.button = button
    this.input = input
    this.args = args
    this.msg = msg
    this.submitting = false
    Promptext.instance = this
    this.update_button()
    msg.show()
    input.focus()
  }

  async submit(alt = false) {
    if (this.submitting) {
      return
    }

    this.submitting = true

    try {
      let ans

      if (alt && this.args.alt_callback) {
        ans = await this.args.alt_callback(this.input.value)
      }
      else {
        ans = await this.args.callback(this.input.value)
      }

      if (!ans) {
        this.msg.close()
      }
    }
    finally {
      this.submitting = false
    }
  }

  insert(text, focus = true) {
    let clean = text.trim()
    let value = this.input.value

    if (value.trim()) {
      let sep = /\s$/.test(value) ? `` : ` `
      this.input.value = `${value}${sep}${clean}`
    }
    else {
      this.input.value = clean
    }

    if ((this.args.max > 0) && (this.input.value.length > this.args.max)) {
      this.input.value = this.input.value.substring(0, this.args.max)
    }

    this.update_button()
    this.input.selectionStart = this.input.value.length
    this.input.selectionEnd = this.input.value.length

    if (focus) {
      this.input.focus()
    }
  }

  button_action(btn) {
    if (btn.callback(this.input.value)) {
      this.msg.close()
    }
  }

  middle_button_action(btn) {
    if (btn.alt_callback) {
      if (btn.alt_callback(this.input.value)) {
        this.msg.close()
      }
    }
  }

  focus() {
    this.input.focus()
  }

  update_button() {
    if (this.args.max > 0) {
      this.button.textContent = `Submit (${this.input.value.length}/${this.args.max})`
    }
    else {
      this.button.textContent = `Submit (${this.input.value.length})`
    }
  }

  is_open() {
    return this.msg.is_open()
  }
}