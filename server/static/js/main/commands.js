App.fade_delay = 100
App.fade_delay_fast = 25
App.fade_step = 0.02
App.fade_interval = null
App.rewind_timeout = null
App.fade_saved_volume = null
App.audio_context = null
App.limiter_node = null
App.reverb_node = null
App.reverb_level = ``
App.bass_node = null
App.treble_node = null
App.bass_boost_enabled = false
App.bass_cut_enabled = false
App.treble_boost_enabled = false
App.treble_cut_enabled = false
App.current_audio_source = null
App.playback_step = 0.05
App.playback_rate_mode = ``
App.video_jump_feedback = false

App.playback_titles = {
  speed: `Speed`,
  pitch: `Pitch`,
}

App.jump_popup_delay = 5000
App.rotate_popup_delay = 5000
App.copy_url_popup_delay = 3000

// Preset parameters for each reverb level.
App.REVERB_LEVELS = {
  low: {
    mix: 0.2,
    seconds: 1.6,
    decay: 4.5,
    pre_delay: 0.015,
    lowpass: 8500,
  },
  mid: {
    mix: 0.55,
    seconds: 3.0,
    decay: 3.5,
    pre_delay: 0.03,
    lowpass: 7000,
  },
  high: {
    mix: 0.8,
    seconds: 4.8,
    decay: 2.4,
    pre_delay: 0.045,
    lowpass: 5500,
  },
}

App.LIVE_EFFECT_PARAMS = [`speed`, `pitch`, `reverb`, `bass`, `treble`]
App.EFFECT_PARAMS = [`speed`, `pitch`, `reverb`, `bass`, `treble`, `t`]
App.pending_video_time = null

App.toggle_commands = () => {
  if (App.multimedia_embed()) {
    if (App.msg_video_commands && App.msg_video_commands.is_open()) {
      App.msg_video_commands.close()
    }
    else {
      App.show_video_commands()
    }
  }
  else if (App.image_embed()) {
    if (App.msg_image_commands && App.msg_image_commands.is_open()) {
      App.msg_image_commands.close()
    }
    else {
      App.show_image_commands()
    }
  }
}

App.show_commands = () => {
  if (App.multimedia_embed()) {
    App.show_video_commands()
  }
  else if (App.image_embed()) {
    App.show_image_commands()
  }
}

App.show_video_commands = () => {
  App.setup_video_commands_opts(true)
}

App.show_image_commands = () => {
  App.setup_image_commands_opts(true)
}

App.video_jump = (feedback = false) => {
  let video = App.get_video()

  if (video) {
    if (video.paused) {
      App.video_jump_enabled = true
      App.video_jump_feedback = feedback
      video.play()
    }
    else {
      App.video_jump_action(feedback)
    }
  }
}

App.video_jump_action = (feedback = App.video_jump_feedback) => {
  App.video_jump_enabled = false
  App.video_jump_feedback = false
  App.pending_video_time = null
  let video = App.get_video()

  if (video) {
    let duration = video.duration

    if (Number.isFinite(duration) && (duration > 0)) {
      let min = parseInt(0.1 * duration)
      let max = parseInt(0.9 * duration)
      let random_time = App.random_int({min, max})
      video.currentTime = random_time

      if (feedback) {
        App.corner_msg({
          text: `Jumped to ${parseInt(random_time)}s`,
          delay: App.jump_popup_delay,
          on_click: () => {
            App.video_jump_action(true)
          },
        })
      }
    }
  }
}

App.clear_video_fade = () => {
  if (App.fade_interval) {
    clearInterval(App.fade_interval)
    App.fade_interval = null
  }

  if (App.rewind_timeout) {
    clearTimeout(App.rewind_timeout)
    App.rewind_timeout = null
  }
}

App.get_fade_target_volume = (video) => {
  if ((App.fade_saved_volume !== null) && (App.fade_saved_volume > 0)) {
    return App.fade_saved_volume
  }

  if (video.volume > 0) {
    return video.volume
  }

  return 1.0
}

App.video_rewind = (seconds = 0) => {
  App.pending_video_time = null
  let video = App.get_video()

  if (!video) {
    return
  }

  if (seconds > 0) {
    App.clear_video_fade()

    if (App.fade_saved_volume !== null) {
      video.volume = App.fade_saved_volume
      App.fade_saved_volume = null
    }

    video.currentTime = Math.max(0, video.currentTime - seconds)
    video.play()
    return
  }

  let target_volume = App.get_fade_target_volume(video)
  App.fade_saved_volume = target_volume

  function action() {
    video.currentTime = 0

    App.rewind_timeout = setTimeout(() => {
      App.rewind_timeout = null
      video.volume = target_volume
      App.fade_saved_volume = null
      video.play()
    }, 200)
  }

  if (video.paused) {
    App.clear_video_fade()
    action()
  }
  else {
    App.video_fade_out_fast(() => {
      action()
    })
  }
}

App.format_playback_rate = (rate) => {
  return rate.toFixed(2).replace(/\.?0+$/, ``)
}

App.sync_playback_titles = () => {
  App.set_msg_title(`video_speed`, App.playback_titles.speed)
  App.set_msg_title(`video_pitch`, App.playback_titles.pitch)
}

App.update_playback_title = (mode) => {
  let video = App.get_video()

  if (!video) {
    return
  }

  let playback = App.format_playback_rate(video.playbackRate)

  if (mode === `speed`) {
    App.playback_titles.speed = `Speed: ${playback}x`
    App.playback_titles.pitch = `Pitch`
  }
  else if (mode === `pitch`) {
    App.playback_titles.pitch = `Pitch: ${playback}x`
    App.playback_titles.speed = `Speed`
  }
  else {
    return
  }

  App.sync_playback_titles()
}

App.playback_change = (mode, action) => {
  let video = App.get_video()

  if (!video) {
    return
  }

  let rate

  if (App.playback_rate_mode !== mode) {
    rate = 1.0
  }
  else {
    rate = video.playbackRate
  }

  if (action === `increase`) {
    rate = Math.min(10, rate + App.playback_step)
  }
  else if (action === `decrease`) {
    rate = Math.max(0.1, rate - App.playback_step)
  }

  rate = Math.round(rate * 100) / 100
  App.set_video_playback(rate, mode)
  App.update_playback_title(mode)
}

App.increase_playback = (mode) => {
  App.playback_change(mode, `increase`)
}

App.decrease_playback = (mode) => {
  App.playback_change(mode, `decrease`)
}

App.video_slower = () => {
  let video = App.get_video()

  if (video) {
    App.set_video_preserve_pitch(true)
    App.decrease_playback(`speed`)
  }
}

App.video_faster = () => {
  let video = App.get_video()

  if (video) {
    App.set_video_preserve_pitch(true)
    App.increase_playback(`speed`)
  }
}

App.video_speed_reset = () => {
  let video = App.get_video()

  if (video) {
    App.set_video_preserve_pitch(true)
    App.set_video_playback(1.0, `speed`)
    App.update_playback_title(`speed`)
  }
}

App.set_video_playback = (value, mode, sync_url = true) => {
  let video = App.get_video()

  if (video) {
    let is_default = Math.abs(value - 1.0) < 0.001
    let final_value = is_default ? 1.0 : value
    video.defaultPlaybackRate = final_value
    video.playbackRate = final_value
    App.playback_rate_mode = is_default ? `` : mode

    if (is_default) {
      App.button_highlight(`video_commands_opts_speed`, false)
      App.button_highlight(`video_commands_opts_pitch`, false)
    }
    else if (mode === `speed`) {
      App.button_highlight(`video_commands_opts_pitch`, false)
      App.button_highlight(`video_commands_opts_speed`, true)
    }
    else if (mode === `pitch`) {
      App.button_highlight(`video_commands_opts_speed`, false)
      App.button_highlight(`video_commands_opts_pitch`, true)
    }

    if (sync_url) {
      App.sync_effects_url()
    }
  }
}

App.video_fade_in = () => {
  let video = App.get_video()

  if (video) {
    let target_volume = App.get_fade_target_volume(video)
    App.clear_video_fade()
    App.fade_saved_volume = target_volume
    video.volume = 0
    video.play()

    App.fade_interval = setInterval(() => {
      if (video.volume < target_volume) {
        video.volume = Math.min(target_volume, video.volume + App.fade_step)
      }
      else {
        App.clear_video_fade()
        App.fade_saved_volume = null
      }
    }, App.fade_delay)
  }
}

App.video_fade_out = (callback, delay = App.fade_delay, restore_volume = true) => {
  let video = App.get_video()

  if (video) {
    if ((App.fade_saved_volume === null) && (video.volume > 0)) {
      App.fade_saved_volume = video.volume
    }

    App.clear_video_fade()

    App.fade_interval = setInterval(() => {
      if (video.volume > 0) {
        video.volume = Math.max(0, video.volume - App.fade_step)
      }
      else {
        App.clear_video_fade()
        video.pause()

        if (restore_volume && (App.fade_saved_volume !== null)) {
          video.volume = App.fade_saved_volume
          App.fade_saved_volume = null
        }

        if (callback) {
          callback()
        }
      }
    }, delay)
  }
}

App.video_fade_out_fast = (callback) => {
  App.video_fade_out(callback, App.fade_delay_fast, false)
}

App.create_limiter_node = () => {
  if (!App.audio_context) {
    return
  }

  let comp = App.audio_context.createDynamicsCompressor()
  comp.threshold.value = -1.5
  comp.knee.value = 6
  comp.ratio.value = 12
  comp.attack.value = 0.003
  comp.release.value = 0.1
  App.limiter_node = comp
}

App.init_audio_context = () => {
  if (App.audio_context) {
    if (App.audio_context.state === `suspended`) {
      App.audio_context.resume()
    }

    return true
  }

  try {
    App.audio_context = new (window.AudioContext || window.webkitAudioContext)()
    App.create_bass_node()
    App.create_treble_node()
    App.create_reverb_node()
    App.create_limiter_node()
    App.bass_node.output.connect(App.treble_node.input)
    App.treble_node.output.connect(App.reverb_node.input)
    App.reverb_node.output.connect(App.limiter_node)
    App.limiter_node.connect(App.audio_context.destination)
    App.sync_audio_effects()
    let video = App.get_video()

    if (video) {
      App.setup_audio_context(video)
    }

    return true
  }
  catch (e) {
    return false
  }
}

App.setup_audio_context = (video) => {
  if (!App.init_audio_context()) {
    return false
  }

  if (App.audio_context.state === `suspended`) {
    App.audio_context.resume()
  }

  if (!App.current_audio_source || (video.audioSource !== App.current_audio_source)) {
    try {
      if (App.current_audio_source) {
        App.current_audio_source.disconnect()
      }

      let source = video.audioSource || App.audio_context.createMediaElementSource(video)
      video.audioSource = source
      App.current_audio_source = source
      source.connect(App.bass_node.input)
    }
    catch (e) {
      if (e.name === `InvalidStateError`) {
        return true
      }

      return false
    }
  }

  return true
}

App.video_pitch_up = () => {
  let video = App.get_video()

  if (video) {
    App.set_video_preserve_pitch(false)
    App.increase_playback(`pitch`)
  }
}

App.video_pitch_down = () => {
  let video = App.get_video()

  if (video) {
    App.set_video_preserve_pitch(false)
    App.decrease_playback(`pitch`)
  }
}

App.video_pitch_reset = () => {
  let video = App.get_video()

  if (video) {
    App.set_video_preserve_pitch(true)
    App.set_video_playback(1.0, `pitch`)
    App.update_playback_title(`pitch`)
  }
}

App.set_video_preserve_pitch = (value) => {
  let video = App.get_video()

  if (video) {
    try {
      if (`preservesPitch` in video) {
        video.preservesPitch = value
      }

      if (`mozPreservesPitch` in video) {
        video.mozPreservesPitch = value
      }

      if (`webkitPreservesPitch` in video) {
        video.webkitPreservesPitch = value
      }
    }
    catch (e) {
      App.print_error(`Could not set pitch flag:`, e)
    }
  }
}

App.create_reverb_node = () => {
  if (!App.audio_context) {
    return
  }

  try {
    let ac = App.audio_context
    let input_gain = ac.createGain()
    let convolver = ac.createConvolver()
    let dry_gain = ac.createGain()
    let wet_gain = ac.createGain()
    let output_gain = ac.createGain()
    let pre_delay = ac.createDelay(1.0)
    pre_delay.delayTime.value = 0.03
    let lowpass = ac.createBiquadFilter()
    lowpass.type = `lowpass`
    lowpass.frequency.value = 7 * 1000
    lowpass.Q.value = 0.7
    let comp = ac.createDynamicsCompressor()
    comp.threshold.value = -18
    comp.knee.value = 20
    comp.ratio.value = 2
    comp.attack.value = 0.008
    comp.release.value = 0.25
    convolver.normalize = true
    dry_gain.gain.value = 1.0
    wet_gain.gain.value = 0.0
    output_gain.gain.value = 1.0

    App.reverb_node = {
      input: input_gain,
      convolver,
      pre_delay,
      lowpass,
      dry: dry_gain,
      wet: wet_gain,
      comp,
      output: output_gain,
      buffers: {},
      current_level: ``,
      last_mix: 0,
      is_active: false,
      wet_connected: false,
      disconnect_timeout: null,
    }

    let reverb = App.reverb_node

    // Dry path stays connected for zero-overhead unity pass-through
    reverb.input.connect(reverb.dry)
    reverb.dry.connect(reverb.output)

    // Internal wet chain (attached to input/output only while reverb is active)
    reverb.pre_delay.connect(reverb.convolver)
    reverb.convolver.connect(reverb.lowpass)
    reverb.lowpass.connect(reverb.wet)
    reverb.wet.connect(reverb.comp)

    reverb.connect_wet = () => {
      if (reverb.disconnect_timeout) {
        clearTimeout(reverb.disconnect_timeout)
        reverb.disconnect_timeout = null
      }

      if (!reverb.wet_connected) {
        reverb.input.connect(reverb.pre_delay)
        reverb.comp.connect(reverb.output)
        reverb.wet_connected = true
      }

      reverb.is_active = true
    }

    reverb.disconnect_wet = () => {
      reverb.is_active = false

      if (reverb.disconnect_timeout) {
        clearTimeout(reverb.disconnect_timeout)
      }

      // Detach wet chain after fade-out completes so convolver idles at 0 CPU
      reverb.disconnect_timeout = setTimeout(() => {
        reverb.disconnect_timeout = null

        if (!reverb.is_active && reverb.wet_connected) {
          try {
            reverb.input.disconnect(reverb.pre_delay)
            reverb.comp.disconnect(reverb.output)
          }
          catch (e) {
            App.print_error(`Could not disconnect reverb wet path:`, e)
          }

          reverb.wet_connected = false
        }
      }, 120)
    }
  }
  catch (e) {
    App.print_error(`Could not create reverb node:`, e)
  }
}

// Generates a stereo impulse response buffer for the given reverb preset.
App.create_impulse_response = (preset = App.REVERB_LEVELS.mid) => {
  try {
    let ac = App.audio_context
    let sample_rate = ac.sampleRate
    let seconds = preset.seconds
    let length = Math.floor(sample_rate * seconds)
    let impulse = ac.createBuffer(2, length, sample_rate)
    let early_times = [0.007, 0.013, 0.021, 0.033]
    let early_gains = [0.6, 0.45, 0.32, 0.22]
    let tail_ramp_samples = Math.floor(sample_rate * 0.04)

    for (let channel = 0; channel < 2; channel++) {
      let data = impulse.getChannelData(channel)

      for (let j = 0; j < early_times.length; j++) {
        let t = early_times[j] + (channel === 0 ? 0.000 : 0.0015)
        let idx = Math.floor(t * sample_rate)

        if (idx < length) {
          let gain = early_gains[j]

          for (let k = -8; k <= 8; k++) {
            let p = idx + k

            if ((p >= 0) && (p < length)) {
              let window = 1 - Math.abs(k) / 8
              data[p] += gain * window * 0.45
            }
          }
        }
      }

      let decay = preset.decay

      for (let i = 0; i < length; i++) {
        let t = i / length
        let attack = i < tail_ramp_samples ? i / tail_ramp_samples : 1
        let env = Math.pow(1 - t, decay) * attack
        let noise = ((Math.random() * 2) - 1) * env * 0.5
        data[i] += noise
      }

      for (let i = Math.floor(length * 0.85); i < length; i++) {
        let fade = (length - i) / (length * 0.15)
        data[i] *= fade
      }
    }

    return impulse
  }
  catch (e) {
    App.print_error(`Could not create impulse response:`, e)
    return null
  }
}

// Returns true when the given string is a supported reverb preset key.
App.is_reverb_level = (level) => {
  return Object.prototype.hasOwnProperty.call(App.REVERB_LEVELS, level)
}

// Returns a cached impulse response buffer for the given reverb level.
App.get_reverb_buffer = (level) => {
  if (!App.reverb_node || !App.is_reverb_level(level)) {
    return null
  }

  let buffers = App.reverb_node.buffers

  if (!buffers[level]) {
    buffers[level] = App.create_impulse_response(App.REVERB_LEVELS[level])
  }

  return buffers[level]
}

App.create_bass_node = () => {
  if (!App.audio_context) {
    return
  }

  try {
    let ac = App.audio_context
    let bass_filter = ac.createBiquadFilter()
    bass_filter.type = `lowshelf`
    bass_filter.frequency.value = 320
    bass_filter.gain.value = 0

    App.bass_node = {
      input: bass_filter,
      bass_filter,
      output: bass_filter,
      is_active: false,
    }
  }
  catch (e) {
    App.print_error(`Could not create bass boost node:`, e)
  }
}

App.create_treble_node = () => {
  if (!App.audio_context) {
    return
  }

  try {
    let ac = App.audio_context
    let treble_filter = ac.createBiquadFilter()
    treble_filter.type = `highshelf`
    treble_filter.frequency.value = 3200
    treble_filter.gain.value = 0

    App.treble_node = {
      input: treble_filter,
      treble_filter,
      output: treble_filter,
      is_active: false,
    }
  }
  catch (e) {
    App.print_error(`Could not create treble boost node:`, e)
  }
}

App.set_bass_gain = (gain_db) => {
  if (!App.bass_node || !App.audio_context) {
    return
  }

  let ac = App.audio_context
  let now = ac.currentTime
  let clamped_gain = Math.max(-12, Math.min(12, gain_db))
  let param = App.bass_node.bass_filter.gain

  if (typeof param.cancelAndHoldAtTime === `function`) {
    param.cancelAndHoldAtTime(now)
  }
  else {
    param.cancelScheduledValues(now)
  }

  param.setTargetAtTime(clamped_gain, now, 0.015)

  if (clamped_gain === 0) {
    App.bass_node.is_active = false
    App.button_highlight(`video_commands_opts_bass`, false)
  }
  else {
    App.bass_node.is_active = true
    App.button_highlight(`video_commands_opts_bass`)
  }
}

App.set_treble_gain = (gain_db) => {
  if (!App.treble_node || !App.audio_context) {
    return
  }

  let ac = App.audio_context
  let now = ac.currentTime
  let clamped_gain = Math.max(-12, Math.min(12, gain_db))
  let param = App.treble_node.treble_filter.gain

  if (typeof param.cancelAndHoldAtTime === `function`) {
    param.cancelAndHoldAtTime(now)
  }
  else {
    param.cancelScheduledValues(now)
  }

  param.setTargetAtTime(clamped_gain, now, 0.015)

  if (clamped_gain === 0) {
    App.treble_node.is_active = false
    App.button_highlight(`video_commands_opts_treble`, false)
  }
  else {
    App.treble_node.is_active = true
    App.button_highlight(`video_commands_opts_treble`)
  }
}

App.ramp_audio_param = (param, value, now, ramp_time) => {
  let end = now + ramp_time

  try {
    if (typeof param.cancelAndHoldAtTime === `function`) {
      param.cancelAndHoldAtTime(now)
    }
    else {
      param.cancelScheduledValues(now)
      param.setValueAtTime(param.value, now)
    }

    param.linearRampToValueAtTime(value, end)
  }
  catch (e) {
    param.setValueAtTime(value, end)
  }
}

App.set_reverb_mix = (mix) => {
  if (!App.reverb_node || !App.audio_context) {
    return
  }

  let ac = App.audio_context
  let node = App.reverb_node
  let clamped = Math.max(0, Math.min(1, mix))

  // Avoid redundant scheduling
  if (Math.abs(clamped - node.last_mix) < 0.002) {
    return
  }

  let now = ac.currentTime
  let ramp_time = 0.03

  if (clamped === 0) {
    App.ramp_audio_param(node.dry.gain, 1.0, now, ramp_time)
    App.ramp_audio_param(node.wet.gain, 0.0, now, ramp_time)
    node.disconnect_wet()
  }
  else {
    node.connect_wet()

    // Equal-power wet/dry crossfade (convolver.normalize = true already normalizes IR energy)
    let percept = Math.pow(clamped, 0.6)
    let t = percept * Math.PI / 2
    let dry_level = Math.cos(t)
    let wet_level = Math.sin(t)
    App.ramp_audio_param(node.dry.gain, dry_level, now, ramp_time)
    App.ramp_audio_param(node.wet.gain, wet_level, now, ramp_time)
  }

  node.last_mix = clamped
}

// Configures the reverb convolver, filter, pre-delay, and mix for the given level.
App.apply_reverb_level = (level) => {
  if (!App.reverb_node || !App.audio_context) {
    return
  }

  if (!App.is_reverb_level(level)) {
    App.set_reverb_mix(0.0)
    return
  }

  let preset = App.REVERB_LEVELS[level]
  let node = App.reverb_node

  if (node.current_level !== level) {
    let buffer = App.get_reverb_buffer(level)

    if (!buffer) {
      return
    }

    let now = App.audio_context.currentTime
    node.convolver.buffer = buffer
    App.ramp_audio_param(node.pre_delay.delayTime, preset.pre_delay, now, 0.03)
    App.ramp_audio_param(node.lowpass.frequency, preset.lowpass, now, 0.03)
    node.current_level = level
  }

  App.set_reverb_mix(preset.mix)
}

App.video_reverb_on = (level = `mid`) => {
  if (!App.is_reverb_level(level)) {
    return
  }

  let video = App.get_video()

  if (video) {
    if (!App.setup_audio_context(video)) {
      return
    }

    if (App.reverb_node) {
      App.reverb_level = level
      App.button_highlight(`video_commands_opts_reverb`)
      App.apply_reverb_level(level)
      App.sync_video_reverb_menu()
      App.sync_effects_url()
    }
  }
}

App.video_reverb_off = () => {
  if (!App.reverb_level) {
    return
  }

  let video = App.get_video()

  if (video) {
    App.reverb_level = ``
    App.button_highlight(`video_commands_opts_reverb`, false)

    if (App.reverb_node) {
      App.set_reverb_mix(0.0)
    }

    App.sync_video_reverb_menu()
    App.sync_effects_url()
  }
}

App.video_reverb_toggle = (level = `mid`) => {
  if (!App.is_reverb_level(level)) {
    return
  }

  if (App.reverb_level === level) {
    App.video_reverb_off()
  }
  else {
    App.video_reverb_on(level)
  }
}

// Syncs button highlight states in the reverb submenu with the active level.
App.sync_video_reverb_menu = () => {
  App.button_highlight(`video_reverb_opts_low`, App.reverb_level === `low`)
  App.button_highlight(`video_reverb_opts_mid`, App.reverb_level === `mid`)
  App.button_highlight(`video_reverb_opts_high`, App.reverb_level === `high`)
}

App.video_bass_boost_toggle = () => {
  if (App.bass_boost_enabled) {
    App.video_bass_boost_off()
  }
  else {
    App.video_bass_boost_on()
  }
}

App.video_bass_boost_on = () => {
  let video = App.get_video()

  if (video) {
    if (!App.setup_audio_context(video)) {
      return
    }

    if (App.bass_node) {
      App.bass_cut_enabled = false
      App.bass_boost_enabled = true
      App.set_bass_gain(6)
      App.sync_video_bass_menu()
      App.sync_effects_url()
    }
  }
}

App.video_bass_boost_off = () => {
  if (!App.bass_boost_enabled) {
    return
  }

  let video = App.get_video()

  if (video) {
    App.bass_boost_enabled = false
    App.button_highlight(`video_commands_opts_bass`, false)

    if (App.bass_node) {
      App.set_bass_gain(0)
    }

    App.sync_video_bass_menu()
    App.sync_effects_url()
  }
}

App.video_bass_cut_toggle = () => {
  if (App.bass_cut_enabled) {
    App.video_bass_cut_off()
  }
  else {
    App.video_bass_cut_on()
  }
}

App.video_bass_cut_on = () => {
  let video = App.get_video()

  if (video) {
    if (!App.setup_audio_context(video)) {
      return
    }

    if (App.bass_node) {
      App.bass_boost_enabled = false
      App.bass_cut_enabled = true
      App.set_bass_gain(-8)
      App.sync_video_bass_menu()
      App.sync_effects_url()
    }
  }
}

App.video_bass_cut_off = () => {
  if (!App.bass_cut_enabled) {
    return
  }

  let video = App.get_video()

  if (video) {
    App.bass_cut_enabled = false
    App.button_highlight(`video_commands_opts_bass`, false)

    if (App.bass_node) {
      App.set_bass_gain(0)
    }

    App.sync_video_bass_menu()
    App.sync_effects_url()
  }
}

App.sync_video_bass_menu = () => {
  App.button_highlight(`video_bass_opts_boost`, App.bass_boost_enabled)
  App.button_highlight(`video_bass_opts_cut`, App.bass_cut_enabled)
}

App.video_treble_boost_toggle = () => {
  if (App.treble_boost_enabled) {
    App.video_treble_boost_off()
  }
  else {
    App.video_treble_boost_on()
  }
}

App.video_treble_boost_on = () => {
  let video = App.get_video()

  if (video) {
    if (!App.setup_audio_context(video)) {
      return
    }

    if (App.treble_node) {
      App.treble_cut_enabled = false
      App.treble_boost_enabled = true
      App.set_treble_gain(6)
      App.sync_video_treble_menu()
      App.sync_effects_url()
    }
  }
}

App.video_treble_boost_off = () => {
  if (!App.treble_boost_enabled) {
    return
  }

  let video = App.get_video()

  if (video) {
    App.treble_boost_enabled = false
    App.button_highlight(`video_commands_opts_treble`, false)

    if (App.treble_node) {
      App.set_treble_gain(0)
    }

    App.sync_video_treble_menu()
    App.sync_effects_url()
  }
}

App.video_treble_cut_toggle = () => {
  if (App.treble_cut_enabled) {
    App.video_treble_cut_off()
  }
  else {
    App.video_treble_cut_on()
  }
}

App.video_treble_cut_on = () => {
  let video = App.get_video()

  if (video) {
    if (!App.setup_audio_context(video)) {
      return
    }

    if (App.treble_node) {
      App.treble_boost_enabled = false
      App.treble_cut_enabled = true
      App.set_treble_gain(-8)
      App.sync_video_treble_menu()
      App.sync_effects_url()
    }
  }
}

App.video_treble_cut_off = () => {
  if (!App.treble_cut_enabled) {
    return
  }

  let video = App.get_video()

  if (video) {
    App.treble_cut_enabled = false
    App.button_highlight(`video_commands_opts_treble`, false)

    if (App.treble_node) {
      App.set_treble_gain(0)
    }

    App.sync_video_treble_menu()
    App.sync_effects_url()
  }
}

App.sync_video_treble_menu = () => {
  App.button_highlight(`video_treble_opts_boost`, App.treble_boost_enabled)
  App.button_highlight(`video_treble_opts_cut`, App.treble_cut_enabled)
}

App.image_rotate = (direction) => {
  App.show_modal_image()
  let image = DOM.el(`#modal_image`)

  if (!image) {
    return
  }

  App.unexpand_modal_image()

  if (!image.dataset.rotation) {
    image.dataset.rotation = 0
  }

  let current_rotation = parseInt(image.dataset.rotation)

  if (direction === `clockwise`) {
    current_rotation += 90
  }
  else if (direction === `counterclockwise`) {
    current_rotation -= 90
  }

  image.dataset.rotation = current_rotation
  App.update_modal_image_rotation()

  App.corner_msg({
    mode: `modal_image`,
    text: `Click: Clockwise | Middle: Counter`,
    delay: App.rotate_popup_delay,
    on_click: () => {
      App.image_rotate(`clockwise`)
    },
    on_middle_click: () => {
      App.image_rotate(`counterclockwise`)
    },
  })
}

App.update_modal_image_rotation = () => {
  let image = DOM.el(`#modal_image`)
  let container = DOM.el(`#modal_image_container`)

  if (!image || !container) {
    return
  }

  let current_rotation = parseInt(image.dataset.rotation || 0)
  let is_sideways = Math.abs(current_rotation) % 180 === 90

  if (is_sideways && (container.clientWidth > 0) && (container.clientHeight > 0)) {
    image.style.setProperty(`--rotated_width`, `${container.clientHeight}px`)
    image.style.setProperty(`--rotated_height`, `${container.clientWidth}px`)
    image.classList.add(`rotated_sideways`)
  }
  else {
    image.classList.remove(`rotated_sideways`)
    image.style.removeProperty(`--rotated_width`)
    image.style.removeProperty(`--rotated_height`)
  }

  image.style.transform = `rotate(${current_rotation}deg)`
}

App.reset_image_rotation = () => {
  let image = DOM.el(`#modal_image`)

  if (!image) {
    return
  }

  image.dataset.rotation = 0
  image.classList.remove(`rotated_sideways`)
  image.style.removeProperty(`--rotated_width`)
  image.style.removeProperty(`--rotated_height`)
  image.style.transform = `rotate(0deg)`
}

// Returns true when any Web Audio effect is currently enabled.
App.has_audio_effects = () => {
  return Boolean(App.reverb_level) || App.bass_boost_enabled || App.bass_cut_enabled || App.treble_boost_enabled || App.treble_cut_enabled
}

// Applies the current Web Audio effect flags to the initialized audio nodes.
App.sync_audio_effects = () => {
  if (!App.audio_context) {
    return
  }

  if (App.bass_boost_enabled) {
    App.set_bass_gain(6)
  }
  else if (App.bass_cut_enabled) {
    App.set_bass_gain(-8)
  }
  else if (App.bass_node && App.bass_node.is_active) {
    App.set_bass_gain(0)
  }

  if (App.treble_boost_enabled) {
    App.set_treble_gain(6)
  }
  else if (App.treble_cut_enabled) {
    App.set_treble_gain(-8)
  }
  else if (App.treble_node && App.treble_node.is_active) {
    App.set_treble_gain(0)
  }

  if (App.reverb_level) {
    App.apply_reverb_level(App.reverb_level)
    App.button_highlight(`video_commands_opts_reverb`)
  }
  else if (App.reverb_node && App.reverb_node.is_active) {
    App.set_reverb_mix(0.0)
    App.button_highlight(`video_commands_opts_reverb`, false)
  }
}

// Syncs button highlight states in the video commands menu with active effects.
App.sync_video_commands_menu = () => {
  App.button_highlight(`video_commands_opts_speed`, App.playback_rate_mode === `speed`)
  App.button_highlight(`video_commands_opts_pitch`, App.playback_rate_mode === `pitch`)
  App.button_highlight(`video_commands_opts_reverb`, Boolean(App.reverb_level))
  App.button_highlight(`video_commands_opts_bass`, App.bass_boost_enabled || App.bass_cut_enabled)
  App.button_highlight(`video_commands_opts_treble`, App.treble_boost_enabled || App.treble_cut_enabled)
}

// Resets all playback and audio effects back to their default state.
App.video_reset_effects = () => {
  let video = App.get_video()

  if (video) {
    App.set_video_preserve_pitch(true)
    App.set_video_playback(1.0, ``, false)
  }
  else {
    App.playback_rate_mode = ``
  }

  App.playback_titles.speed = `Speed`
  App.playback_titles.pitch = `Pitch`
  App.sync_playback_titles()
  App.reverb_level = ``
  App.bass_boost_enabled = false
  App.bass_cut_enabled = false
  App.treble_boost_enabled = false
  App.treble_cut_enabled = false
  App.sync_audio_effects()
  App.sync_video_commands_menu()
  App.sync_video_reverb_menu()
  App.sync_video_bass_menu()
  App.sync_video_treble_menu()
  App.sync_effects_url()
}

// Parses a reverb query parameter, returning a valid level or empty string.
App.parse_effect_reverb = (raw) => {
  if (raw === null) {
    return ``
  }

  let reverb_val = raw.trim().toLowerCase()

  if (App.is_reverb_level(reverb_val)) {
    return reverb_val
  }

  if ([`1`, `true`, `on`, `medium`].includes(reverb_val)) {
    return `mid`
  }

  return ``
}

// Parses and clamps a speed or pitch query parameter, returning null if invalid or default.
App.parse_effect_rate = (raw) => {
  if (raw === null) {
    return null
  }

  let trimmed = raw.trim()

  if (!trimmed) {
    return null
  }

  let rate = Number(trimmed)

  if (!Number.isFinite(rate)) {
    return null
  }

  rate = Math.max(0.1, Math.min(10, rate))
  rate = Math.round(rate * 100) / 100

  if (Math.abs(rate - 1.0) < 0.001) {
    return null
  }

  return rate
}

// Parses a timestamp query parameter in seconds, returning null if invalid or non-positive.
App.parse_effect_time = (raw) => {
  if (raw === null) {
    return null
  }

  let trimmed = raw.trim()

  if (!trimmed) {
    return null
  }

  let seconds = Number(trimmed)

  if (!Number.isFinite(seconds) || (seconds <= 0)) {
    return null
  }

  return Math.round(seconds * 100) / 100
}

// Seeks the media element to a pending URL timestamp once metadata is ready.
App.apply_pending_video_time = () => {
  if (App.pending_video_time === null) {
    return
  }

  let video = App.get_video()

  if (!video || (video.readyState < 1)) {
    return
  }

  let target = App.pending_video_time
  App.pending_video_time = null

  if (Number.isFinite(video.duration) && (video.duration > 0)) {
    target = Math.min(target, Math.max(0, video.duration - 0.1))
  }

  try {
    video.currentTime = target
  }
  catch (e) {
    App.print_error(`Could not seek to timestamp:`, e)
  }
}

// Writes active non-default media effect parameters onto a URL object.
App.write_effect_params = (url) => {
  for (let key of App.LIVE_EFFECT_PARAMS) {
    url.searchParams.delete(key)
  }

  let video = App.get_video()

  if (video) {
    let rate = Math.round(video.playbackRate * 100) / 100

    if (Math.abs(rate - 1.0) >= 0.001) {
      let formatted = App.format_playback_rate(rate)

      if (App.playback_rate_mode === `speed`) {
        url.searchParams.set(`speed`, formatted)
      }
      else if (App.playback_rate_mode === `pitch`) {
        url.searchParams.set(`pitch`, formatted)
      }
    }
  }

  if (App.reverb_level) {
    url.searchParams.set(`reverb`, App.reverb_level)
  }

  if (App.bass_boost_enabled) {
    url.searchParams.set(`bass`, `boost`)
  }
  else if (App.bass_cut_enabled) {
    url.searchParams.set(`bass`, `cut`)
  }

  if (App.treble_boost_enabled) {
    url.searchParams.set(`treble`, `boost`)
  }
  else if (App.treble_cut_enabled) {
    url.searchParams.set(`treble`, `cut`)
  }
}

// Updates the address bar so query parameters always reflect active media effects.
App.sync_effects_url = () => {
  let url = new URL(window.location.href)
  App.write_effect_params(url)
  let next_url = url.toString()

  if (next_url !== window.location.href) {
    window.history.replaceState({}, document.title, next_url)
  }
}

// Builds the current post URL with query parameters for all active media effects.
App.get_effects_url = (include_time = false) => {
  let url = new URL(window.location.href)
  App.write_effect_params(url)
  url.searchParams.delete(`t`)
  let video = App.get_video()

  if (include_time && video) {
    let current = App.pending_video_time !== null ? App.pending_video_time : video.currentTime
    let seconds = Math.floor(current)

    if (Number.isFinite(seconds) && (seconds > 0)) {
      url.searchParams.set(`t`, String(seconds))
    }
  }

  return url.toString()
}

// Copies the post URL including active effect parameters (and optional timestamp) to the clipboard.
App.copy_effects_url = (include_time = false) => {
  let url = App.get_effects_url(include_time)
  let parsed = new URL(url)
  let t = parsed.searchParams.get(`t`)
  let text = t ? `URL copied (${t}s)` : `URL copied`

  App.copy_to_clipboard(url).then(() => {
    App.corner_msg({
      text,
      delay: App.copy_url_popup_delay,
      on_click: () => {
        App.close_corner_msg()
      },
    })
  }).catch(() => {
    App.msgbox(url)
  })
}

// Reads effect parameters from the URL, applies them, and keeps valid params in the address bar.
App.apply_url_effects = () => {
  let url = new URL(window.location.href)
  let has_effect_param = App.EFFECT_PARAMS.some(key => url.searchParams.has(key))

  if (!has_effect_param) {
    return
  }

  let raw_speed = url.searchParams.get(`speed`)
  let raw_pitch = url.searchParams.get(`pitch`)
  let raw_reverb = url.searchParams.get(`reverb`)
  let raw_bass = url.searchParams.get(`bass`)
  let raw_treble = url.searchParams.get(`treble`)
  let raw_time = url.searchParams.get(`t`)
  let video = App.get_video()

  if (!video) {
    return
  }

  let pitch_rate = App.parse_effect_rate(raw_pitch)
  let speed_rate = App.parse_effect_rate(raw_speed)

  if (pitch_rate !== null) {
    App.set_video_preserve_pitch(false)
    App.set_video_playback(pitch_rate, `pitch`, false)
    App.update_playback_title(`pitch`)
  }
  else if (speed_rate !== null) {
    App.set_video_preserve_pitch(true)
    App.set_video_playback(speed_rate, `speed`, false)
    App.update_playback_title(`speed`)
  }

  let reverb_level = App.parse_effect_reverb(raw_reverb)

  if (reverb_level) {
    App.reverb_level = reverb_level
  }

  if (raw_bass !== null) {
    let bass_val = raw_bass.trim().toLowerCase()

    if (bass_val === `boost`) {
      App.bass_boost_enabled = true
      App.bass_cut_enabled = false
    }
    else if (bass_val === `cut`) {
      App.bass_boost_enabled = false
      App.bass_cut_enabled = true
    }
  }

  if (raw_treble !== null) {
    let treble_val = raw_treble.trim().toLowerCase()

    if (treble_val === `boost`) {
      App.treble_boost_enabled = true
      App.treble_cut_enabled = false
    }
    else if (treble_val === `cut`) {
      App.treble_boost_enabled = false
      App.treble_cut_enabled = true
    }
  }

  let time_seconds = App.parse_effect_time(raw_time)

  if (time_seconds !== null) {
    App.pending_video_time = time_seconds
    App.apply_pending_video_time()
  }

  // Keep valid active effect parameters in the address bar and drop invalid or default ones.
  App.write_effect_params(url)

  if (time_seconds !== null) {
    url.searchParams.set(`t`, String(time_seconds))
  }
  else {
    url.searchParams.delete(`t`)
  }

  let next_url = url.toString()

  if (next_url !== window.location.href) {
    window.history.replaceState({}, document.title, next_url)
  }

  // Web Audio effects are deferred until AudioContext initializes on interaction or playback.
  if (App.audio_context) {
    App.sync_audio_effects()
  }

  App.sync_video_commands_menu()
  App.sync_video_reverb_menu()
  App.sync_video_bass_menu()
  App.sync_video_treble_menu()
}