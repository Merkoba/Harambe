App.storage_available = false

// Load saved client preferences from localStorage and clean up any legacy preference cookies.
App.get_storage = () => {
  let obj = {}

  try {
    let storage = localStorage.getItem(App.ls_storage)

    if (storage) {
      let parsed = JSON.parse(storage)

      if (parsed && (typeof parsed === `object`) && !Array.isArray(parsed)) {
        obj = parsed
      }
    }

    App.storage_available = true
  }
  catch (err) {
    App.storage_available = false
  }

  App.storage = obj
  App.migrate_legacy_cookies()
}

// Persist App.storage to localStorage, returning true on success.
App.save_storage = () => {
  try {
    localStorage.setItem(App.ls_storage, JSON.stringify(App.storage))
    App.storage_available = true
    return true
  }
  catch (err) {
    App.storage_available = false
    return false
  }
}

App.storage_value = (what, fallback) => {
  let value = App.storage[what]

  if (value === undefined) {
    return fallback
  }

  return value
}

// Migrate any leftover legacy preference cookies into localStorage and expire them.
App.migrate_legacy_cookies = () => {
  if (!document.cookie) {
    return
  }

  let legacy_prefs = [`theme`, `font_size`, `font_family`]
  let all_legacy = [`welcomed`, ...legacy_prefs]
  let found = {}

  for (let part of document.cookie.split(`;`)) {
    let trimmed = part.trim()
    let eq = trimmed.indexOf(`=`)

    if (eq <= 0) {
      continue
    }

    let name = trimmed.slice(0, eq)

    if (all_legacy.includes(name)) {
      found[name] = trimmed.slice(eq + 1)
    }
  }

  let changed = false

  for (let name of legacy_prefs) {
    if ((found[name] !== undefined) && found[name] && !App.storage[name]) {
      App.storage[name] = found[name]
      changed = true
    }
  }

  if (changed) {
    App.save_storage()
  }

  for (let name of all_legacy) {
    if (found[name] !== undefined) {
      document.cookie = `${name}=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/`
    }
  }
}