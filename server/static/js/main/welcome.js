App.apply_theme_colors = (colors) => {
  if (!colors) {
    return
  }

  App.set_css_var(`background_color`, `rgb(${colors.background_color})`)
  App.set_css_var(`accent_color`, `rgb(${colors.accent_color})`)
  App.set_css_var(`accent_color_text`, `rgb(${colors.accent_color_text})`)
  App.set_css_var(`text_color`, `rgb(${colors.text_color})`)
  App.set_css_var(`link_color`, `rgb(${colors.link_color})`)
  App.set_css_var(`frame_color`, `rgba(${colors.text_color}, 0.5)`)
  App.set_css_var(`button_border`, `rgba(${colors.text_color}, 0.25)`)
  App.set_css_var(`button_background_color_1`, `rgb(${colors.button_background_color_1})`)
  App.set_css_var(`button_background_color_2`, `rgb(${colors.button_background_color_2})`)
  App.set_css_var(`button_background_color_3`, `rgb(${colors.button_background_color_3})`)
  App.set_css_var(`button_text_color`, `rgb(${colors.button_text_color})`)
  App.set_css_var(`alt_color`, `rgb(${colors.alt_color})`)
  App.set_css_var(`highlight_color`, `rgba(${colors.text_color}, 0.2)`)
  App.set_css_var(`modal_background`, `rgba(${colors.background_color}, 0.8)`)
  App.set_css_var(`contrast_background`, `rgba(${colors.text_color}, 0.1)`)
}

App.init = () => {
  let cards = DOM.els(`.theme_card`)
  let filter_btns = DOM.els(`.filter_pill`)
  let selected_name_el = DOM.el(`#selected_theme_name`)
  let continue_btn = DOM.el(`#welcome_continue_btn`)
  let cancel_btn = DOM.el(`#welcome_cancel_btn`)
  let random_btn = DOM.el(`#random_theme_btn`)
  let default_btn = DOM.el(`#default_theme_btn`)

  let current_key = App.welcome_initial_theme || App.theme
  let current_filter = `all`

  function get_card(key) {
    return cards.find(card => card.dataset.theme === key)
  }

  function update_selected_ui(key) {
    for (let card of cards) {
      let active = card.dataset.theme === key
      card.classList.toggle(`selected`, active)
      card.setAttribute(`aria-pressed`, active ? `true` : `false`)
    }

    let active_card = get_card(key)

    if (selected_name_el) {
      selected_name_el.textContent = active_card ? active_card.dataset.name : key
    }
  }

  function select_theme(key, save = true) {
    if (!App.theme_colors || !App.theme_colors[key]) {
      return
    }

    current_key = key
    App.apply_theme_colors(App.theme_colors[key])
    update_selected_ui(key)

    if (save) {
      App.set_theme(key)
    }
  }

  function finish() {
    App.set_cookie(`welcomed`, `1`)
    App.set_theme(current_key)
    App.location(App.welcome_next || `/`)
  }

  function apply_filter(tone) {
    current_filter = tone

    for (let btn of filter_btns) {
      btn.classList.toggle(`active`, btn.dataset.filter === tone)
    }

    for (let card of cards) {
      let visible = (tone === `all`) || (card.dataset.tone === tone)
      card.classList.toggle(`hidden`, !visible)
    }
  }

  for (let card of cards) {
    DOM.ev(card, `click`, () => {
      select_theme(card.dataset.theme)
    })

    DOM.ev(card, `dblclick`, () => {
      select_theme(card.dataset.theme)
      finish()
    })
  }

  for (let btn of filter_btns) {
    DOM.ev(btn, `click`, () => {
      apply_filter(btn.dataset.filter || `all`)
    })
  }

  if (random_btn) {
    DOM.ev(random_btn, `click`, () => {
      let pool = cards.filter(card => !card.classList.contains(`hidden`))

      if (pool.length > 1) {
        pool = pool.filter(card => card.dataset.theme !== current_key)
      }

      if (!pool.length) {
        return
      }

      let pick = pool[Math.floor(Math.random() * pool.length)]
      select_theme(pick.dataset.theme)
      pick.scrollIntoView({behavior: `smooth`, block: `nearest`})
    })
  }

  if (default_btn) {
    DOM.ev(default_btn, `click`, () => {
      let def_card = get_card(App.theme)

      if (def_card && def_card.classList.contains(`hidden`)) {
        apply_filter(`all`)
      }

      select_theme(App.theme)

      if (def_card) {
        def_card.scrollIntoView({behavior: `smooth`, block: `nearest`})
      }
    })
  }

  if (continue_btn) {
    DOM.ev(continue_btn, `click`, () => {
      finish()
    })
  }

  if (cancel_btn) {
    DOM.ev(cancel_btn, `click`, () => {
      if (App.welcome_had_theme_cookie && App.welcome_initial_theme) {
        App.set_theme(App.welcome_initial_theme)
      }
      else {
        App.clear_cookie(`theme`)
      }

      App.location(App.welcome_next || `/`)
    })
  }

  update_selected_ui(current_key)
}

