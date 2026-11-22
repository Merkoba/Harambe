App.show_settings = () => {
  let created = App.msg_settings !== undefined

  if (!created) {
    App.make_msg(`settings`, `Settings`)
  }

  App.msg_settings.show()

  if (created) {
    let select = DOM.el(`#settings_theme`)

    if (select) {
      select.value = App.get_cookie(`theme`) || App.theme
    }
  }

  if (!created) {
    let select = DOM.el(`#settings_theme`)

    for (let [i, theme] of App.themes.entries()) {
      let option = DOM.create(`option`)
      option.value = theme[0]
      option.textContent = theme[1]
      select.appendChild(option)

      let desc = DOM.create(`option`, `info_option`)
      desc.value = ``
      desc.textContent = theme[2]
      desc.disabled = true
      select.appendChild(desc)

      if (i < App.themes.length - 1) {
        let hr = DOM.create(`hr`)
        select.append(hr)
      }
    }

    select.value = App.get_cookie(`theme`) || App.theme

    DOM.ev(select, `change`, () => {
      App.set_theme(select.value)
    })

    App.cycle_select(`theme`)

    DOM.ev(`#settings_theme_picker`, `click`, () => {
      if (window.location.pathname === `/welcome`) {
        App.msg_settings.close()
        return
      }

      let next = encodeURIComponent(`${window.location.pathname}${window.location.search}`)
      App.location(`/welcome?from=settings&next=${next}`)
    })

    let font_size = DOM.el(`#settings_font_size`)
    font_size.value = App.sanitize_font_size(App.get_cookie(`font_size`) || App.font_size)

    function save_font_size() {
      font_size.value = App.sanitize_font_size(font_size.value)
      App.set_cookie(`font_size`, font_size.value)
    }

    DOM.ev(font_size, `blur`, () => {
      save_font_size()
    })

    DOM.ev(font_size, `keydown`, (e) => {
      if (e.key === `Enter`) {
        save_font_size()
      }
    })

    let fs_cycles = []

    for (let i = App.min_font_size; i <= App.max_font_size; i += 1) {
      fs_cycles.push(String(i))
    }

    App.register_cycle(fs_cycles, `font_size`, false)

    let font_family = DOM.el(`#settings_font_family`)
    font_family.value = App.get_cookie(`font_family`) || App.font_family

    DOM.ev(font_family, `blur`, () => {
      App.set_cookie(`font_family`, font_family.value)
    })

    let ff_cycles = [
      `serif`,
      `sans-serif`,
      `monospace`,
      `cursive`,
      `fantasy`,
    ]

    App.register_cycle(ff_cycles, `font_family`)

    DOM.ev(`#settings_reset`, `click`, () => {
      if (confirm(`Are you sure you want to reset the settings?`)) {
        App.clear_cookie(`theme`)
        App.clear_cookie(`font_size`)
        App.clear_cookie(`font_family`)
        App.reload()
      }
    })

    DOM.ev(`#settings_apply`, `click`, () => {
      save_font_size()
      App.reload()
    })

    App.register_default_setting(`font_size`, `18`)
    App.register_default_setting(`font_family`, `sans-serif`)
  }
}

App.register_cycle = (cycles, name, wrap = true) => {
  let prev = DOM.el(`#settings_${name}_prev`)
  let next = DOM.el(`#settings_${name}_next`)
  let el = DOM.el(`#settings_${name}`)
  let item = el.closest(`.settings_item`)

  function action(dir) {
    let current = el.value
    let index = cycles.indexOf(current)

    if (dir === `next`) {
      index += 1
    }
    else if (dir === `prev`) {
      index -= 1
    }

    if (wrap) {
      if (index < 0) {
        index = cycles.length - 1
      }
      else if (index >= cycles.length) {
        index = 0
      }
    }
    else if ((index < 0) || (index >= cycles.length)) {
      return
    }

    el.value = cycles[index]
    App.set_cookie(name, el.value)
  }

  DOM.ev(prev, `click`, () => {
    action(`prev`)
  })

  DOM.ev(next, `click`, () => {
    action(`next`)
  })

  DOM.ev(item, `wheel`, (e) => {
    action(e.deltaY < 0 ? `next` : `prev`)
    e.preventDefault()
  })
}

App.cycle_select = (name) => {
  let select = DOM.el(`#settings_${name}`)

  DOM.ev(select, `wheel`, (e) => {
    let cycles = Array.from(select.options)
      .filter(o => !o.disabled)
      .map(option => option.value)

    if (cycles.length < 2) {
      return
    }

    let current = select.value
    let index = cycles.indexOf(current)
    let dir = e.deltaY < 0 ? `prev` : `next`

    if (dir === `next`) {
      index += 1
    }
    else if (dir === `prev`) {
      index -= 1
    }

    if ((index < 0) || (index >= cycles.length)) {
      return
    }

    select.value = cycles[index]
    App.set_theme(select.value)
    e.preventDefault()
  })
}

App.set_theme = (value) => {
  App.set_cookie(`theme`, value)

  let select = DOM.el(`#settings_theme`)

  if (select && (select.value !== value)) {
    select.value = value
  }
}

App.sanitize_font_size = (value) => {
  let num = parseInt(String(value).trim(), 10)

  if (isNaN(num)) {
    num = parseInt(App.font_size, 10) || 18
  }

  if (num < App.min_font_size) {
    num = App.min_font_size
  }
  else if (num > App.max_font_size) {
    num = App.max_font_size
  }

  return String(num)
}

App.register_default_setting = (name, value) => {
  DOM.ev(`#settings_label_${name}`, `auxclick`, (e) => {
    if (e.button === 1) {
      DOM.el(`#settings_${name}`).value = value
      App.set_cookie(name, value)
    }
  })
}