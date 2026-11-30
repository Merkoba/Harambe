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
App.cmd_popup_delay = 4000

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
App.audio_downloading = false
App.BASS_BOOST_DB = 6
App.BASS_CUT_DB = -8
App.TREBLE_BOOST_DB = 6
App.TREBLE_CUT_DB = -8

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

// Creates the output limiter compressor node for the given audio context.
App.create_limiter_for_context = (ac) => {
  let comp = ac.createDynamicsCompressor()
  comp.threshold.value = -1.5
  comp.knee.value = 6
  comp.ratio.value = 12
  comp.attack.value = 0.003
  comp.release.value = 0.1
  return comp
}

App.create_limiter_node = () => {
  if (!App.audio_context) {
    return
  }

  App.limiter_node = App.create_limiter_for_context(App.audio_context)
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

// Generates a stereo impulse response buffer for the given reverb preset and audio context.
App.create_impulse_response = (preset = App.REVERB_LEVELS.mid, ac = App.audio_context) => {
  try {
    if (!ac) {
      return null
    }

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

// Computes equal-power dry and wet gain levels for a normalized reverb mix value.
App.get_reverb_mix_gains = (mix) => {
  let clamped = Math.max(0, Math.min(1, mix))

  if (clamped === 0) {
    return [1.0, 0.0]
  }

  let percept = Math.pow(clamped, 0.6)
  let t = percept * Math.PI / 2
  return [Math.cos(t), Math.sin(t)]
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
    let [dry_level, wet_level] = App.get_reverb_mix_gains(clamped)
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

// Builds the interactive corner popup content with clockwise and counterclockwise rotate buttons.
App.create_rotate_popup = () => {
  let container = DOM.create(`div`, `corner_msg_actions`)
  let label = DOM.create(`span`, `corner_msg_label`)
  label.textContent = `Rotate`
  let buttons = DOM.create(`div`, `corner_msg_buttons`)
  let clockwise_btn = DOM.create(`button`, `corner_msg_btn`)
  clockwise_btn.type = `button`
  clockwise_btn.textContent = `↻ Clockwise`
  clockwise_btn.title = `Rotate image clockwise`
  let counter_btn = DOM.create(`button`, `corner_msg_btn`)
  counter_btn.type = `button`
  counter_btn.textContent = `↺ Counter`
  counter_btn.title = `Rotate image counterclockwise`

  DOM.ev(clockwise_btn, `click`, (e) => {
    e.stopPropagation()
    App.image_rotate(`clockwise`)
  })

  DOM.ev(counter_btn, `click`, (e) => {
    e.stopPropagation()
    App.image_rotate(`counterclockwise`)
  })

  buttons.append(clockwise_btn, counter_btn)
  container.append(label, buttons)
  return container
}

// Shows or refreshes the image rotation corner popup.
App.show_rotate_popup = () => {
  if (App.msg_corner && App.msg_corner.is_open() && (App.corner_mode === `modal_image`)) {
    App.msg_corner.show()
    return
  }

  App.corner_msg({
    mode: `modal_image`,
    content: App.create_rotate_popup(),
    delay: App.rotate_popup_delay,
  })
}

App.image_rotate = (direction) => {
  if (!App.msg_image || !App.msg_image.is_open()) {
    App.show_modal_image()
  }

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
  App.show_rotate_popup()
}

App.update_modal_image_rotation = () => {
  let image = DOM.el(`#modal_image`)
  let container = DOM.el(`#modal_image_container`)

  if (!image || !container) {
    return
  }

  // Update the titlebar before measuring container height for sideways sizing.
  if (App.update_modal_image_title) {
    App.update_modal_image_title()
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

  App.sync_cmd_links()
}

// Returns the canonical query string for all active live media effects, or empty string.
App.get_active_cmd_query = () => {
  let parts = []
  let video = App.get_video()

  if (video) {
    let rate = Math.round(video.playbackRate * 100) / 100

    if (Math.abs(rate - 1.0) >= 0.001) {
      let formatted = App.format_playback_rate(rate)

      if (App.playback_rate_mode === `pitch`) {
        parts.push(`pitch=${formatted}`)
      }
      else if (App.playback_rate_mode === `speed`) {
        parts.push(`speed=${formatted}`)
      }
    }
  }

  if (App.reverb_level && App.is_reverb_level(App.reverb_level)) {
    parts.push(`reverb=${App.reverb_level}`)
  }

  if (App.bass_boost_enabled) {
    parts.push(`bass=boost`)
  }
  else if (App.bass_cut_enabled) {
    parts.push(`bass=cut`)
  }

  if (App.treble_boost_enabled) {
    parts.push(`treble=boost`)
  }
  else if (App.treble_cut_enabled) {
    parts.push(`treble=cut`)
  }

  return parts.join(`&`)
}

// Returns the shareable /cmd/... reaction token for currently active live effects, or empty string.
App.get_active_cmd_token = () => {
  let query = App.get_active_cmd_query()
  return query ? `/cmd/${query}` : ``
}

// Highlights any rendered cmd_link elements matching the active live effects.
App.sync_cmd_links = () => {
  if (!App.multimedia_embed()) {
    return
  }

  let active_live = App.get_active_cmd_query()

  for (let el of DOM.els(`.cmd_link`)) {
    let live = el.dataset.cmdLive || ``
    let is_active = Boolean(active_live) && (live === active_live)
    el.classList.toggle(`cmd_link_active`, is_active)

    if (el.dataset.cmd === `reset`) {
      el.title = `Click to reset Cmd filters`
    }
    else if (is_active) {
      el.title = `Active — click again to reset Cmd filters`
    }
    else {
      let label_el = DOM.el(`.cmd_link_label`, el)
      let label = (label_el && label_el.textContent) || el.textContent
      el.title = `Click to apply: ${label}`
    }
  }
}

// Builds the corner popup content for an applied cmd_link with an inline Reset button.
App.create_cmd_feedback_popup = (label, show_reset = true) => {
  let container = DOM.create(`div`, `corner_msg_actions`)
  let text = DOM.create(`span`, `corner_msg_label`)
  text.textContent = label
  container.append(text)

  if (show_reset) {
    let buttons = DOM.create(`div`, `corner_msg_buttons`)
    let reset_btn = DOM.create(`button`, `corner_msg_btn`)
    reset_btn.type = `button`
    reset_btn.textContent = `Reset`
    reset_btn.title = `Reset all Cmd filters`

    DOM.ev(reset_btn, `click`, (e) => {
      e.stopPropagation()
      App.video_reset_effects()
      App.show_cmd_applied_feedback(null, true)
    })

    buttons.append(reset_btn)
    container.append(buttons)
  }

  return container
}

// Shows non-intrusive corner feedback when a cmd_link is applied or toggled off.
App.show_cmd_applied_feedback = (parsed, was_reset = false) => {
  if (was_reset) {
    App.corner_msg({
      mode: `cmd_link`,
      text: `Cmd filters reset`,
      delay: App.cmd_popup_delay,
      on_click: () => {
        App.close_corner_msg()
      },
    })

    return
  }

  if (!parsed) {
    return
  }

  App.corner_msg({
    mode: `cmd_link`,
    content: App.create_cmd_feedback_popup(parsed.label, Boolean(parsed.live_key)),
    delay: App.cmd_popup_delay,
    on_click: () => {
      App.close_corner_msg()
    },
  })
}

// Applies a cmd_link filter preset in real time without pausing playback or scrolling.
App.apply_cmd_spec = (raw, opts = {}) => {
  let video = App.get_video()

  if (!video || !App.multimedia_embed()) {
    return false
  }

  let parsed = App.parse_cmd_spec(raw)

  if (!parsed) {
    return false
  }

  if (parsed.reset) {
    App.video_reset_effects()

    if (opts.feedback !== false) {
      App.show_cmd_applied_feedback(parsed, true)
    }

    return true
  }

  // Clicking the already-active live filter link toggles effects back to normal.
  let current_live = App.get_active_cmd_query()
  let is_same_live = Boolean(parsed.live_key) && (parsed.live_key === current_live)

  if ((opts.toggle !== false) && is_same_live && (parsed.t === null)) {
    App.video_reset_effects()

    if (opts.feedback !== false) {
      App.show_cmd_applied_feedback(parsed, true)
    }

    return true
  }

  if (parsed.pitch !== null) {
    App.set_video_preserve_pitch(false)
    App.set_video_playback(parsed.pitch, `pitch`, false)
    App.update_playback_title(`pitch`)
  }
  else if (parsed.speed !== null) {
    App.set_video_preserve_pitch(true)
    App.set_video_playback(parsed.speed, `speed`, false)
    App.update_playback_title(`speed`)
  }
  else {
    App.set_video_preserve_pitch(true)
    App.set_video_playback(1.0, ``, false)
    App.playback_titles.speed = `Speed`
    App.playback_titles.pitch = `Pitch`
    App.sync_playback_titles()
  }

  App.reverb_level = parsed.reverb
  App.bass_boost_enabled = parsed.bass === `boost`
  App.bass_cut_enabled = parsed.bass === `cut`
  App.treble_boost_enabled = parsed.treble === `boost`
  App.treble_cut_enabled = parsed.treble === `cut`

  if (App.has_audio_effects()) {
    App.setup_audio_context(video)
  }

  App.sync_audio_effects()

  if (parsed.t !== null) {
    if (video.readyState >= 1) {
      let target = parsed.t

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
    else {
      App.pending_video_time = parsed.t
    }
  }

  App.sync_video_commands_menu()
  App.sync_video_reverb_menu()
  App.sync_video_bass_menu()
  App.sync_video_treble_menu()
  App.sync_effects_url()

  if (opts.feedback !== false) {
    App.show_cmd_applied_feedback(parsed, false)
  }

  return true
}

// Opens the reaction prompt pre-filled with the active Cmd filter link.
App.share_effects_reaction = () => {
  if (!App.can_react) {
    App.login_feedback()
    return
  }

  let token = App.get_active_cmd_token()

  if (!token) {
    App.popmsg(`No active Cmd filters to share`)
    return
  }

  App.react_prompt(null, token)
}

// Inserts the active Cmd filter link into an open reaction prompt.
App.insert_cmd_reaction = () => {
  if (!App.can_react) {
    App.close_modals()
    App.login_feedback()
    return
  }

  let token = App.get_active_cmd_token()

  if (!token) {
    App.popmsg(`No active Cmd filters`, () => {
      if (Promptext.instance && Promptext.instance.msg.is_open()) {
        Promptext.instance.focus()
      }
    })

    return
  }

  if (Promptext.instance) {
    Promptext.instance.insert(token)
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
  App.sync_cmd_links()
}

// Yields back to the browser event loop so status UI updates can paint.
App.yield_frame = () => {
  return new Promise((resolve) => {
    setTimeout(resolve, 0)
  })
}

// Updates the active flash modal text when one is currently displayed.
App.update_flash = (text) => {
  if (App.msg_flash) {
    App.msg_flash.set(text)
  }
}

// Captures a snapshot of all currently active media audio effects.
App.get_active_audio_effects = () => {
  let video = App.get_video()
  let rate = 1.0
  let rate_mode = ``

  if (video && App.playback_rate_mode) {
    let current = Math.round(video.playbackRate * 100) / 100

    if (Number.isFinite(current) && (Math.abs(current - 1.0) >= 0.001)) {
      rate = current
      rate_mode = App.playback_rate_mode
    }
  }

  let bass_db = 0

  if (App.bass_boost_enabled) {
    bass_db = App.BASS_BOOST_DB
  }
  else if (App.bass_cut_enabled) {
    bass_db = App.BASS_CUT_DB
  }

  let treble_db = 0

  if (App.treble_boost_enabled) {
    treble_db = App.TREBLE_BOOST_DB
  }
  else if (App.treble_cut_enabled) {
    treble_db = App.TREBLE_CUT_DB
  }

  return {
    rate,
    rate_mode,
    reverb: App.is_reverb_level(App.reverb_level) ? App.reverb_level : ``,
    bass_db,
    treble_db,
  }
}

// Builds a sanitized .wav download filename reflecting the post name and active effects.
App.get_effects_download_filename = (effects) => {
  let raw_base = (App.post && (App.post.original || App.post.name)) || `audio`
  let cleaned = ``

  for (let ch of raw_base) {
    let code = ch.charCodeAt(0)

    if ((code < 32) || `<>:"/\\|?*`.includes(ch)) {
      cleaned += `_`
    }
    else {
      cleaned += ch
    }
  }

  let base = cleaned.trim()

  if (!base) {
    base = `audio`
  }

  let tags = []

  if (effects.rate_mode === `speed`) {
    tags.push(`speed-${App.format_playback_rate(effects.rate)}x`)
  }
  else if (effects.rate_mode === `pitch`) {
    tags.push(`pitch-${App.format_playback_rate(effects.rate)}x`)
  }

  if (effects.reverb) {
    tags.push(`reverb-${effects.reverb}`)
  }

  if (effects.bass_db > 0) {
    tags.push(`bass-boost`)
  }
  else if (effects.bass_db < 0) {
    tags.push(`bass-cut`)
  }

  if (effects.treble_db > 0) {
    tags.push(`treble-boost`)
  }
  else if (effects.treble_db < 0) {
    tags.push(`treble-cut`)
  }

  if (tags.length > 0) {
    return `${base}_${tags.join(`_`)}.wav`
  }

  return `${base}.wav`
}

// Decodes an encoded audio or video ArrayBuffer into an AudioBuffer.
App.decode_audio_buffer = (ctx, array_buffer) => {
  return new Promise((resolve, reject) => {
    try {
      let result = ctx.decodeAudioData(array_buffer, resolve, reject)

      if (result && (typeof result.then === `function`)) {
        result.then(resolve, reject)
      }
    }
    catch (err) {
      reject(err)
    }
  })
}

// Starts rendering an OfflineAudioContext, supporting both Promise and callback APIs.
App.render_offline_context = (offline_ctx) => {
  return new Promise((resolve, reject) => {
    offline_ctx.oncomplete = (e) => {
      resolve(e.renderedBuffer)
    }

    try {
      let result = offline_ctx.startRendering()

      if (result && (typeof result.then === `function`)) {
        result.then(resolve, reject)
      }
    }
    catch (err) {
      reject(err)
    }
  })
}

// Time-stretches an AudioBuffer without changing pitch using WSOLA overlap-add.
App.time_stretch_audio_buffer = async (ctx, audio_buffer, rate) => {
  let input_len = audio_buffer.length

  if (!rate || (Math.abs(rate - 1.0) < 0.001) || (input_len === 0)) {
    return audio_buffer
  }

  let num_channels = audio_buffer.numberOfChannels
  let sample_rate = audio_buffer.sampleRate
  let output_len = Math.max(1, Math.round(input_len / rate))
  let window_size = Math.max(256, 2 * Math.round(sample_rate * 0.02))
  let half_win = window_size / 2
  let input_channels = []

  for (let ch = 0; ch < num_channels; ch++) {
    input_channels.push(audio_buffer.getChannelData(ch))
  }

  // Very short buffers cannot form a full WSOLA window; fall back to linear sampling.
  if (input_len <= window_size) {
    let short_buf = ctx.createBuffer(num_channels, output_len, sample_rate)

    for (let ch = 0; ch < num_channels; ch++) {
      let src = input_channels[ch]
      let dst = short_buf.getChannelData(ch)

      for (let i = 0; i < output_len; i++) {
        let pos = i * rate
        let idx = Math.floor(pos)
        let frac = pos - idx
        let s0 = idx < input_len ? src[idx] : 0
        let s1 = (idx + 1) < input_len ? src[idx + 1] : s0
        dst[i] = s0 + (s1 - s0) * frac
      }
    }

    return short_buf
  }

  // Mix down to mono for cross-correlation so all channels stay phase-locked.
  let mono = new Float32Array(input_len)

  if (num_channels === 1) {
    mono.set(input_channels[0])
  }
  else {
    let inv_ch = 1 / num_channels

    for (let i = 0; i < input_len; i++) {
      let sum = 0

      for (let ch = 0; ch < num_channels; ch++) {
        sum += input_channels[ch][i]
      }

      mono[i] = sum * inv_ch
    }
  }

  // Periodic Hann window guarantees exact constant-overlap-add at 50% hop.
  let hann = new Float32Array(window_size)

  for (let i = 0; i < window_size; i++) {
    hann[i] = 0.5 * (1 - Math.cos(2 * Math.PI * i / window_size))
  }

  let out_channels = []

  for (let ch = 0; ch < num_channels; ch++) {
    let out_ch = new Float32Array(output_len)
    let in_ch = input_channels[ch]

    for (let i = 0; (i < half_win) && (i < output_len); i++) {
      out_ch[i] = in_ch[i]
    }

    for (let i = half_win; (i < window_size) && (i < output_len); i++) {
      out_ch[i] = in_ch[i] * hann[i]
    }

    out_channels.push(out_ch)
  }

  let search_radius = Math.max(64, Math.round(sample_rate * 0.015))
  let corr_step = Math.max(1, Math.floor(sample_rate / 6000))
  let fine_corr_step = Math.max(1, Math.floor(corr_step / 2))
  let coarse_lag_step = Math.max(1, Math.floor(sample_rate / 6000))
  let max_start = input_len - window_size
  let prev_in_pos = 0
  let frame_count = 0

  function score_candidate(cand, ref_start, step) {
    let dot = 0
    let energy = 0

    for (let i = 0; i < half_win; i += step) {
      let a = mono[ref_start + i]
      let b = mono[cand + i]
      dot += a * b
      energy += b * b
    }

    if (energy <= 1e-12) {
      return -Infinity
    }

    return dot / Math.sqrt(energy)
  }

  for (let out_pos = half_win; out_pos < output_len; out_pos += half_win) {
    let target_in = Math.round(out_pos * rate)
    let clamped_target = Math.max(0, Math.min(max_start, target_in))
    let ref_start = Math.max(0, Math.min(input_len - half_win, prev_in_pos + half_win))
    let best_in = clamped_target
    let ref_energy = 0

    for (let i = 0; i < half_win; i += corr_step) {
      let sample = mono[ref_start + i]
      ref_energy += sample * sample
    }

    if (ref_energy > 1e-12) {
      let min_in = Math.max(0, clamped_target - search_radius)
      let max_in = Math.min(max_start, clamped_target + search_radius)
      let coarse_best = clamped_target
      let coarse_score = -Infinity

      for (let cand = min_in; cand <= max_in; cand += coarse_lag_step) {
        let score = score_candidate(cand, ref_start, corr_step)

        if (score > coarse_score) {
          coarse_score = score
          coarse_best = cand
        }
      }

      let fine_min = Math.max(min_in, coarse_best - coarse_lag_step)
      let fine_max = Math.min(max_in, coarse_best + coarse_lag_step)
      let fine_score = -Infinity

      for (let cand = fine_min; cand <= fine_max; cand++) {
        let score = score_candidate(cand, ref_start, fine_corr_step)

        if (score > fine_score) {
          fine_score = score
          best_in = cand
        }
      }
    }

    let limit = Math.min(window_size, output_len - out_pos, input_len - best_in)

    for (let ch = 0; ch < num_channels; ch++) {
      let in_ch = input_channels[ch]
      let out_ch = out_channels[ch]

      for (let i = 0; i < limit; i++) {
        out_ch[out_pos + i] += in_ch[best_in + i] * hann[i]
      }
    }

    prev_in_pos = best_in
    frame_count += 1

    if ((frame_count % 1000) === 0) {
      await App.yield_frame()
    }
  }

  let output_buffer = ctx.createBuffer(num_channels, output_len, sample_rate)

  for (let ch = 0; ch < num_channels; ch++) {
    output_buffer.getChannelData(ch).set(out_channels[ch])
  }

  return output_buffer
}

// Wires the live EQ, reverb, and limiter effect graph inside an OfflineAudioContext.
App.build_offline_effects_chain = (offline_ctx, source, effects) => {
  let bass_filter = offline_ctx.createBiquadFilter()
  bass_filter.type = `lowshelf`
  bass_filter.frequency.value = 320
  bass_filter.gain.value = effects.bass_db
  let treble_filter = offline_ctx.createBiquadFilter()
  treble_filter.type = `highshelf`
  treble_filter.frequency.value = 3200
  treble_filter.gain.value = effects.treble_db
  let limiter = App.create_limiter_for_context(offline_ctx)
  source.connect(bass_filter)
  bass_filter.connect(treble_filter)

  if (effects.reverb) {
    let preset = App.REVERB_LEVELS[effects.reverb]
    let impulse = App.create_impulse_response(preset, offline_ctx)

    if (!impulse) {
      throw new Error(`Could not generate reverb impulse response`)
    }

    let reverb_input = offline_ctx.createGain()
    let dry_gain = offline_ctx.createGain()
    let wet_gain = offline_ctx.createGain()
    let reverb_output = offline_ctx.createGain()
    let pre_delay = offline_ctx.createDelay(1.0)
    pre_delay.delayTime.value = preset.pre_delay
    let convolver = offline_ctx.createConvolver()
    convolver.normalize = true
    convolver.buffer = impulse
    let lowpass = offline_ctx.createBiquadFilter()
    lowpass.type = `lowpass`
    lowpass.frequency.value = preset.lowpass
    lowpass.Q.value = 0.7
    let wet_comp = offline_ctx.createDynamicsCompressor()
    wet_comp.threshold.value = -18
    wet_comp.knee.value = 20
    wet_comp.ratio.value = 2
    wet_comp.attack.value = 0.008
    wet_comp.release.value = 0.25
    let [dry_level, wet_level] = App.get_reverb_mix_gains(preset.mix)
    dry_gain.gain.value = dry_level
    wet_gain.gain.value = wet_level
    treble_filter.connect(reverb_input)
    reverb_input.connect(dry_gain)
    dry_gain.connect(reverb_output)
    reverb_input.connect(pre_delay)
    pre_delay.connect(convolver)
    convolver.connect(lowpass)
    lowpass.connect(wet_gain)
    wet_gain.connect(wet_comp)
    wet_comp.connect(reverb_output)
    reverb_output.connect(limiter)
  }
  else {
    treble_filter.connect(limiter)
  }

  limiter.connect(offline_ctx.destination)
}

// Renders a decoded AudioBuffer with all active effects using OfflineAudioContext.
App.render_audio_with_effects = async (decoded_buffer, effects, OfflineCtx, decode_ctx) => {
  let source_buffer = decoded_buffer
  let playback_rate = 1.0

  if (effects.rate_mode === `speed`) {
    App.update_flash(`Adjusting speed...`)
    await App.yield_frame()
    source_buffer = await App.time_stretch_audio_buffer(decode_ctx, decoded_buffer, effects.rate)
  }
  else if (effects.rate_mode === `pitch`) {
    playback_rate = effects.rate
  }

  let sample_rate = source_buffer.sampleRate
  let num_channels = effects.reverb ? Math.max(2, source_buffer.numberOfChannels) : source_buffer.numberOfChannels
  let play_duration = source_buffer.duration / playback_rate
  let tail_seconds = 0

  if (effects.reverb) {
    let preset = App.REVERB_LEVELS[effects.reverb]
    tail_seconds = preset.seconds + preset.pre_delay
  }

  let total_frames = Math.max(1, Math.ceil((play_duration + tail_seconds) * sample_rate))
  let offline_ctx = new OfflineCtx(num_channels, total_frames, sample_rate)
  let source = offline_ctx.createBufferSource()
  source.buffer = source_buffer
  source.playbackRate.value = playback_rate
  App.build_offline_effects_chain(offline_ctx, source, effects)
  source.start(0)
  App.update_flash(`Rendering audio...`)
  await App.yield_frame()
  return await App.render_offline_context(offline_ctx)
}

// Encodes an AudioBuffer as an uncompressed 16-bit PCM WAV Blob.
App.encode_audio_buffer_to_wav = (audio_buffer) => {
  let num_channels = audio_buffer.numberOfChannels
  let sample_rate = audio_buffer.sampleRate
  let num_frames = audio_buffer.length
  let bytes_per_sample = 2
  let block_align = num_channels * bytes_per_sample
  let data_size = num_frames * block_align
  let buffer = new ArrayBuffer(44 + data_size)
  let view = new DataView(buffer)

  function write_string(offset, text) {
    for (let i = 0; i < text.length; i++) {
      view.setUint8(offset + i, text.charCodeAt(i))
    }
  }

  write_string(0, `RIFF`)
  view.setUint32(4, 36 + data_size, true)
  write_string(8, `WAVE`)
  write_string(12, `fmt `)
  view.setUint32(16, 16, true)
  view.setUint16(20, 1, true)
  view.setUint16(22, num_channels, true)
  view.setUint32(24, sample_rate, true)
  view.setUint32(28, sample_rate * block_align, true)
  view.setUint16(32, block_align, true)
  view.setUint16(34, 16, true)
  write_string(36, `data`)
  view.setUint32(40, data_size, true)
  let channels = []

  for (let ch = 0; ch < num_channels; ch++) {
    channels.push(audio_buffer.getChannelData(ch))
  }

  let offset = 44

  for (let i = 0; i < num_frames; i++) {
    for (let ch = 0; ch < num_channels; ch++) {
      let sample = Math.max(-1, Math.min(1, channels[ch][i]))
      let int_sample = sample < 0 ? Math.round(sample * 0x8000) : Math.round(sample * 0x7FFF)
      view.setInt16(offset, int_sample, true)
      offset += 2
    }
  }

  return new Blob([buffer], {type: `audio/wav`})
}

// Triggers a browser download for a Blob under the given filename.
App.trigger_blob_download = (blob, filename) => {
  let blob_url = URL.createObjectURL(blob)
  let link = document.createElement(`a`)
  link.href = blob_url
  link.download = filename
  link.style.display = `none`
  document.body.appendChild(link)
  link.click()
  link.remove()

  setTimeout(() => {
    URL.revokeObjectURL(blob_url)
  }, 10000)
}

// Fetches the post's audio/video file, renders its audio track with active effects, and downloads a WAV copy.
App.download_effects_audio = async () => {
  if (App.audio_downloading) {
    return
  }

  let OfflineCtx = window.OfflineAudioContext || window.webkitOfflineAudioContext

  if (!OfflineCtx) {
    App.popmsg(`Offline audio rendering is not supported in this browser`)
    return
  }

  let video = App.get_video()
  let file_btn = DOM.el(`#file_button`)
  let url = (file_btn && file_btn.dataset.href) || (video && (video.currentSrc || video.getAttribute(`src`)))

  if (!url) {
    App.popmsg(`Could not find media file to download`)
    return
  }

  let effects = App.get_active_audio_effects()
  let filename = App.get_effects_download_filename(effects)
  let error_msg = ``
  App.audio_downloading = true
  App.flash(`Loading audio...`)

  try {
    let response = await fetch(url)

    if (!response.ok) {
      throw new Error(`Failed to fetch media file (${response.status})`)
    }

    let array_buffer = await response.arrayBuffer()
    App.update_flash(`Decoding audio...`)
    await App.yield_frame()
    let sample_rate = (App.audio_context && App.audio_context.sampleRate) || 44100
    let decode_ctx = new OfflineCtx(1, 1, sample_rate)
    let decoded_buffer

    try {
      decoded_buffer = await App.decode_audio_buffer(decode_ctx, array_buffer)
    }
    catch (decode_err) {
      App.print_error(`Could not decode audio track: ${decode_err}`)
      error_msg = `Could not decode an audio track from this file`
      return
    }

    if (!decoded_buffer || (decoded_buffer.length === 0) || (decoded_buffer.numberOfChannels === 0)) {
      error_msg = `This file does not contain an audio track`
      return
    }

    let rendered_buffer = await App.render_audio_with_effects(decoded_buffer, effects, OfflineCtx, decode_ctx)
    App.update_flash(`Encoding WAV...`)
    await App.yield_frame()
    let wav_blob = App.encode_audio_buffer_to_wav(rendered_buffer)
    App.trigger_blob_download(wav_blob, filename)
  }
  catch (err) {
    App.print_error(`Could not render audio download: ${err}`)
    error_msg = `Could not render audio download`
  }
  finally {
    App.audio_downloading = false
    App.close_flash()

    if (error_msg) {
      App.popmsg(error_msg)
    }
  }
}