class Tooltip {
  static delay = 500
  static active = null

  constructor(args = {}) {
    let def_args = {
      text: `Tooltip`,
      generate: () => {},
    }

    App.fill_def_args(def_args, args)
    this.args = args
    this.tip = null

    DOM.ev(args.element, `mouseover`, (e) => {
      if (App.is_touch && App.is_touch()) {
        return
      }

      if (this.tip) {
        return
      }

      Tooltip.debouncer.call(e, this)
    })

    DOM.ev(args.element, `mouseout`, () => {
      Tooltip.debouncer.cancel()
      this.hide()
    })
  }

  hide() {
    if (this.tip) {
      this.tip.remove()
      this.tip = null
    }

    if (Tooltip.active === this) {
      Tooltip.active = null
    }
  }

  show(e) {
    // The element may have been re-rendered or removed while the delay was pending
    if (!this.args.element.isConnected) {
      return
    }

    // Only one tooltip at a time; drop one whose element vanished before mouseout fired
    if (Tooltip.active && (Tooltip.active !== this)) {
      Tooltip.active.hide()
    }

    Tooltip.active = this
    let tip = DOM.create(`div`, `tooltip`)
    tip.textContent = this.args.generate()

    // base styles so positioning works regardless of external CSS
    tip.style.position = `fixed`
    tip.style.zIndex = `9999`
    tip.style.padding = `0.5rem`
    tip.style.pointerEvents = `none`
    tip.style.whiteSpace = `nowrap`

    // temporarily place off-screen so we can measure natural size
    tip.style.left = `-10000px`
    tip.style.top = `-10000px`
    this.tip = tip
    document.body.appendChild(tip)
    let bbox = tip.getBoundingClientRect()

    let gap = 12
    let cursor_gap = 10
    let width = bbox.width
    let height = bbox.height
    let left = e.clientX + cursor_gap
    let top = e.clientY + cursor_gap

    // prefer showing to the right/below the cursor, but flip if overflowing
    if (((left + width) + gap) > window.innerWidth) {
      left = e.clientX - width - cursor_gap
    }

    if (((top + height) + gap) > window.innerHeight) {
      top = e.clientY - height - cursor_gap
    }

    // clamp within viewport with padding
    left = Math.min(Math.max(gap, left), Math.max(gap, window.innerWidth - width - gap))
    top = Math.min(Math.max(gap, top), Math.max(gap, window.innerHeight - height - gap))

    tip.style.left = `${left}px`
    tip.style.top = `${top}px`

    // ensure it has a visible background if theme doesn't provide one
    let cs = window.getComputedStyle(tip)
    let bg = cs && cs.backgroundColor ? cs.backgroundColor : `transparent`

    if ((bg === `rgba(0, 0, 0, 0)`) || (bg === `transparent`)) {
      tip.style.background = `rgba(0, 0, 0, 0.85)`
      tip.style.color = `#fff`
      tip.style.borderRadius = `4px`
    }
  }
}

Tooltip.debouncer = App.create_debouncer((e, tip) => {
  tip.show(e)
}, Tooltip.delay)