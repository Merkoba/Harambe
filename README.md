![](screenshot.jpg)

A configurable, self-hosted file uploader and media-sharing platform built with Python (Flask) and vanilla JavaScript.

It supports embedding images, video, audio, text/code/Markdown, PDFs, Flash (via Ruffle), archives, YouTube links, and text-only talk posts, with an admin panel, reactions, samples, media conversions, and customizable themes.

See more screenshots [here](docs/main.md).

---

## Features

- **Rich Media Embeds**: Images, video, audio, syntax-highlighted text/code (Ace), Markdown, PDFs, Flash (Ruffle), archives (`.zip`, `.tar.*`, `.7z`, `.rar`, etc.), and YouTube videos.
- **Multiple Post Modes**: Single files, multi-file zip bundles, Pastebin (multiple text files), URL/bookmark posts (with automatic metadata & YouTube thumbnail fetching), and text-only Talk posts.
- **Browsing & Discovery**: Searchable/sortable post and reaction lists (`/list/posts`, `/list/reactions`), `/fresh`, `/random`, and `/next` navigation filterable by media type, plus sample previews and random overview rolls.
- **Reactions**: Emoji/icon and text reactions on posts.
- **Magic Conversions**: Optional server-side `ffmpeg` conversions (image to JPG, audio to MP3, video to MP4, audio album merging, image+audio to MP4, and multi-image GIF creation).
- **Media Commands**: In-browser playback effects for audio/video (speed, pitch, reverb, bass/treble, fade, jump, rewind, copy URL with effects) and rotation for images.
- **User System & Admin Panel**: Role-based permissions, self-registration with optional invite code and CAPTCHA, optional TOTP two-factor authentication with one-time backup codes and password recovery, per-user upload limits and rate limits, and admin management for posts, users, and reactions.
- **Privacy & Storage Controls**: Public/unlisted posts, SHA-256 deduplication, hotlink control, metadata stripping (`exiftool`), and automatic cleanup when post count or storage limits are reached.
- **Hot-Reloadable Config & Themes**: Edit `server/config.toml` without restarting the server, and choose from 18 built-in themes.

---

## Requirements

- **Python 3.11+**
- **Redis** (required for rate limiting, CAPTCHAs, and OTP challenges)
- **libarchive** (system library required by `libarchive-c` to inspect archives)
- **ffmpeg** and **ffprobe** (required for sample generation and Magic conversions)
- **exiftool** *(optional)* — required for stripping file metadata (`perl-image-exiftool` / `libimage-exiftool-perl`)

> Nix users can enter a dev shell with all Python and system dependencies using `nix develop` (see [flake.nix](flake.nix)).

---

## Installation

1. Clone the repository and enter the `server` directory:

   ```bash
   git clone --depth=1 https://github.com/Merkoba/Harambe harambe
   cd harambe/server
   ```

2. Create a virtual environment and install the Python dependencies:

   ```bash
   python3 -m venv venv
   venv/bin/pip install -r requirements.txt
   ```

3. Make sure **Redis** is installed and running (default port `6379`).

4. Create `server/config.toml` (an empty file is fine to start with defaults; see [Configuration](#config)):

   ```bash
   touch config.toml
   ```

5. Initialize the SQLite database and create the first admin user:

   ```bash
   venv/bin/python schema.py
   venv/bin/python add_admin.py username password
   ```

6. Test locally in development mode:

   ```bash
   venv/bin/python -m flask run --debug --port 4040
   ```

### Production (systemd + Reverse Proxy)

Do not use `flask run --debug` in production — use `gunicorn` (which runs Flask with `debug = False` by default, as long as `FLASK_DEBUG` is not set in the environment).

1. **Configure `server/config.toml`** with production settings (all four are startup-only and require a restart to take effect):

   Generate a random secret key:

   ```bash
   python3 -c "import secrets; print(secrets.token_hex(32))"
   ```

   Add the following to `server/config.toml`:

   ```toml
   app_key = "your-generated-secret-key"
   proxy_count = 1
   secure_cookies = true
   use_x_sendfile = true  # optional: enable only when using Apache mod_xsendfile below
   ```

   - `app_key`: Signing key for session cookies (changing it logs existing users out once).
   - `proxy_count`: Number of reverse proxies in front of Harambe (`1` for Apache/Nginx, `2` for Cloudflare + Apache/Nginx, `0` if exposed directly with no proxy).
   - `secure_cookies`: Set `true` when serving over HTTPS (`false` for plain HTTP).
   - `use_x_sendfile`: Set `true` when Apache `mod_xsendfile` is configured so Apache streams `/file/*`, `/sample/*`, and info pages directly instead of tying up Gunicorn workers. Keep `false` if not using `mod_xsendfile` (including local dev or Nginx).

2. **Create a `systemd` service** (e.g., `/etc/systemd/system/harambe.service`) using `gunicorn`:

   ```ini
   [Unit]
   Description=Gunicorn instance to serve harambe
   After=network.target redis.service

   [Service]
   User=someuser
   Group=www-data
   WorkingDirectory=/home/someuser/harambe/server
   ExecStart=/home/someuser/harambe/server/venv/bin/python -m gunicorn -w 4 --threads 4 "app:app" --bind 127.0.0.1:4040 --timeout 600 --keep-alive 5 --error-logfile /home/someuser/error_harambe.log
   TimeoutStopSec=3

   [Install]
   WantedBy=multi-user.target
   ```

   > - Do not add `--preload` to Gunicorn (the `config.toml` file watcher thread is started at import time and will not survive `fork()`).
   > - If running multiple instances on the same host, give each service its own `WorkingDirectory` / `config.toml` and bind port (e.g., `127.0.0.1:4040`, `127.0.0.1:4041`).

3. **Configure Redis** (`/etc/redis/redis.conf`) with a memory cap so bot traffic cannot grow cache memory unbounded while preserving buffered view counters:

   ```conf
   maxmemory 256mb
   maxmemory-policy volatile-lru
   ```

   *(Use `volatile-lru`, not `allkeys-lru`, so keys without a TTL—such as pending post view counts and the cache epoch—are never evicted before flushing to SQLite.)*

4. **Configure your reverse proxy** to forward the client IP/protocol and offload static/media files:

   #### Apache

   Install `mod_xsendfile` and enable the required Apache modules (`deflate` for gzip compression and `http2` for multiplexing static assets):

   ```bash
   # Debian / Ubuntu (on Fedora/RHEL/Arch install the matching mod_xsendfile package)
   sudo apt install libapache2-mod-xsendfile
   sudo a2enmod ssl proxy proxy_http headers expires deflate xsendfile http2
   ```

   > **Note on HTTP/2 and `mpm_prefork`:** `mod_http2` requires `mpm_event` (or `mpm_worker`) and will not activate under `mpm_prefork`. Check with `sudo apache2ctl -M | grep mpm`. If you are on `mpm_prefork` because of `mod_php`:
   >
   > ```bash
   > # Only if you host PHP sites on the same Apache server (replace 8.x with your PHP version):
   > sudo apt install php-fpm
   > sudo a2enmod proxy_fcgi setenvif
   > sudo a2enconf php8.*-fpm
   >
   > # Switch from mod_php + mpm_prefork to mpm_event + http2:
   > sudo a2dismod php8.* mpm_prefork
   > sudo a2enmod mpm_event http2
   > sudo systemctl restart apache2
   > ```

   Example **Apache** `<VirtualHost>` configuration (enables HTTP/2 + gzip, serves `/static` directly, and hands off `/file`, `/sample`, `/terms`, `/privacy`, and `/robots.txt` via `X-Sendfile`):

   ```apache
   <VirtualHost *:443>
       ServerName example.com
       Protocols h2 http/1.1
       SSLEngine on
       SSLCertificateFile /path/to/cert.crt
       SSLCertificateKeyFile /path/to/cert.key

       # Compress HTML, CSS, JS, and JSON responses
       <IfModule mod_deflate.c>
           AddOutputFilterByType DEFLATE text/html text/plain text/css application/javascript application/json
       </IfModule>

       # 1. Serve /static directly from Apache (never hits Gunicorn)
       ProxyPass /static !
       Alias /static /home/someuser/harambe/server/static
       <Directory /home/someuser/harambe/server/static>
           Require all granted
           Options -Indexes
           <IfModule mod_headers.c>
               Header set Cache-Control "public, max-age=86400"
           </IfModule>
       </Directory>

       # 2. Let Flask hand off /file, /sample, /terms, /privacy, /robots.txt to Apache
       # Requires `use_x_sendfile = true` in server/config.toml
       XSendFile on
       XSendFilePath /home/someuser/harambe_files/files
       XSendFilePath /home/someuser/harambe_files/samples
       XSendFilePath /home/someuser/harambe/server/static

       # 3. Proxy everything else to Gunicorn
       # Keep `ttl` strictly lower than Gunicorn's `--keep-alive` (5s) to avoid stale-socket retries
       ProxyPreserveHost On
       RequestHeader set X-Forwarded-Proto "https"
       ProxyPass / http://127.0.0.1:4040/ timeout=600 ttl=4 keepalive=On retry=0 acquire=3000
       ProxyPassReverse / http://127.0.0.1:4040/

       ErrorLog ${APACHE_LOG_DIR}/error.log
       CustomLog ${APACHE_LOG_DIR}/access.log combined
       LimitRequestBody 522144000
   </VirtualHost>
   ```

   > **Notes for Apache:**
   > - `ProxyPass /static !` must come **before** `ProxyPass /`.
   > - `XSendFilePath` must match the real (symlink-resolved) `files_dir`, `samples_dir`, `server/static`, and any external `custom_banners_path`, `custom_favicon_path`, or `custom_pages_path` directories.
   > - Apache's user (`www-data`) needs traverse (`+x`) permission on parent directories (e.g., `/home/someuser`, which often defaults to `700`/`750`) and read access to the static/files/samples folders.
   > - Validate your vhost syntax before reloading with `sudo apache2ctl configtest`.

   #### Nginx

   Example **Nginx** configuration:

   ```nginx
   client_max_body_size 500M;

   location /static/ {
       alias /home/someuser/harambe/server/static/;
       expires 1d;
       add_header Cache-Control "public, max-age=86400";
   }

   location / {
       proxy_pass http://127.0.0.1:4040;
       proxy_read_timeout 600s;
       proxy_set_header Host $host;
       proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
       proxy_set_header X-Forwarded-Proto $scheme;
   }
   ```

5. **Start or restart the services:**

   ```bash
   sudo systemctl daemon-reload
   sudo systemctl enable --now harambe   # or: sudo systemctl restart harambe
   sudo apache2ctl configtest && sudo systemctl restart apache2   # or: sudo systemctl reload nginx
   ```

6. **Verify production mode:**

   ```bash
   # Confirm Gunicorn (not flask run) is running
   sudo systemctl status harambe
   ps aux | grep -E "gunicorn|flask"

   # Confirm Flask debug is False and production settings are loaded
   cd /home/someuser/harambe/server
   venv/bin/python -c "import app; print('debug:', app.app.debug, 'secure:', app.app.config['SESSION_COOKIE_SECURE'], 'x_sendfile:', app.app.config['USE_X_SENDFILE'], 'proxy_count:', app.config.proxy_count)"
   ```

   Expected output: `debug: False secure: True x_sendfile: True proxy_count: 1`.

---

## Configuration <a name="config"></a>

Settings are configured in `server/config.toml`, which must exist before starting the server. Check [server/config.py](server/config.py) for all available options and their default values.

Example `server/config.toml`:

```toml
files_dir = "/mnt/drive/harambe"
samples_dir = "/mnt/drive/harambe_samples"
uppercase_names = false
post_reaction_limit = 250
max_storage = 50
```

Changes to `server/config.toml` are automatically reloaded at runtime using `watchdog`, so most settings take effect without restarting the server.

A few startup-only settings require a server restart to take effect:
- `app_key` (if left unset or `"fixthis"`, a random secret key is automatically generated and saved to `server/.secret_key`)
- `secure_cookies` (send session cookies only over HTTPS)
- `proxy_count` (number of reverse proxies in front of the app for `X-Forwarded-*` headers)
- `use_x_sendfile` (delegate file streaming to Apache `mod_xsendfile`)
- `redis_port`
- `session_days`
- `file_path`
- `api_upload_endpoint`

Notable options include storage and retention caps (`max_posts`, `max_storage`), deduplication (`allow_same_hash`, `allow_same_value`, `allow_same_talk`), hotlink protection (`allow_hotlinks`), registration controls (`register_enabled`, `register_code`, `captcha_enabled`), and YouTube metadata fetching (`youtube_key`, `fetch_youtube`).

---

## Admin & Users

Admins have access to management pages for posts (`/admin/posts`), users (`/admin/users`), and reactions (`/admin/reactions`).

Create the first admin from the command line:

```bash
venv/bin/python add_admin.py username password
```

Additional users can be created by admins in the admin panel, or self-registered at `/register` when `register_enabled = true` (optionally gated by `register_code` and a Redis-backed image CAPTCHA).

### User Fields & Permissions

| Field | Description |
| --- | --- |
| `username` | Unique login identifier (cannot be changed). |
| `password` | Password used to authenticate. |
| `name` | Public display name shown on posts and reactions. If empty, no name is displayed. |
| `admin` | Grants access to admin pages and moderation actions. |
| `rpm` | Upload requests per minute allowed for this user (`0` uses the global `requests_per_minute`). |
| `max_size` | Maximum upload size in MB for this user (`0` uses `max_size_user`). |
| `reader` | Allows viewing the post/reaction lists and browsing endpoints (`/list`, `/fresh`, `/random`, `/next`). |
| `poster` | Allows uploading files and creating posts (required for both web UI and API uploads). |
| `lister` | Allows the user's `public` posts to appear in public lists and random/next/fresh rolls. |
| `reacter` | Allows reacting to posts. |
| `mage` | Allows using Magic conversion actions. |
| `apiuser` | Allows uploading files through the API endpoint (`false` by default; also requires `poster`). |
| `otp` | Displays whether two-factor authentication is enabled (`Yes`/`No`). Admins can disable OTP for locked-out users via `/admin/users` or `/edit_user/<id>`. |
| `mark` | Optional suffix appended to post names uploaded by this user (e.g., `site.com/post/01jkxsxp4k_wlk` instead of `site.com/post/01jkxsxp4k`). Useful for identifying uploaders from URLs/filenames. |

---

## Post Types & Uploading

- **Single & Multiple Files**: Each post holds one file. Uploading multiple files at once automatically bundles them into a `.zip` archive (unless a multi-file Magic spell is applied). Uploaded archives (`.zip`, `.tar.*`, `.7z`, `.rar`, etc.) are inspected using `libarchive` so their contents can be previewed.
- **Pastebin**: The web interface includes a Pastebin widget to paste text directly (multiple pastes per upload are supported). Specifying a filename with an extension enables syntax highlighting.
- **URL Posts**: Entering a URL as the post title creates a URL/bookmark post. When enabled (`fetch_url`, `fetch_youtube`), Harambe fetches the page title/description — or YouTube title, description, and thumbnail (with an optional `youtube_key`) — and embeds YouTube videos directly.
- **Talk Posts**: Submitting a title and description without any files creates a text-only discussion post.
- **Privacy & Editing**: Posts can be set to `public` or `private` (unlisted). Optionally, private post URLs can be tagged with a query parameter (`mark_private_posts`). Uploaders (when `allow_edit = true`) and admins can edit a post's title, description, filename, and privacy, or delete it.

---

## Browsing, Reactions & Media Commands

### Browsing & Discovery
- `/list/posts` and `/list/reactions` — searchable, sortable, filterable lists with sample previews.
- `/fresh`, `/random`, and `/next` — jump to the latest, a random, or the next post. All three accept an optional media type filter (e.g., `/random/video`, `/fresh/image`, `/next/audio`).
- **Overview Rolls** (`/get_overview`) — displays a grid of random post samples by media type when `show_overview = true`.

### Reactions
Users with the `reacter` permission can add icon/emoji or text reactions to posts, and users/admins can edit or delete reactions.

### Media Commands
Posts with embedded media include a `Cmd` button at the top:
- **Video & Audio**: Jump (random timestamp), Rewind, Speed, Pitch, Reverb (low/mid/high), Bass boost/cut, Treble boost/cut, Fade in/out, and More (Copy URL, Current Time, Download rendered audio, Reset All).
- **Images**: Rotate clockwise and counterclockwise.

---

## Samples

Samples provide quick previews in lists like `/list/posts` and overview rolls:
- **Video**: Extracts a frame (from the midpoint by default) as a `.jpg`.
- **Image / GIF**: Generates a resized `.jpg` (first frame for GIFs).
- **Audio**: Creates a 10-second `.mp3` clip.
- **Text**: Saves the first portion of the file (controlled by `sample_text_bytes`).
- **Archives**: Creates a text listing of contained filenames and sizes.
- **URL & Talk Posts**: Uses the fetched YouTube thumbnail or text summary (URL/title/description).

Clicking a sample icon opens a floating preview popup in the top-right corner. You can navigate previous/next samples with the arrow buttons or keyboard arrow keys, and click the title to open the post.

To generate missing samples for existing posts, run:

```bash
venv/bin/python genthumbs.py
```

---

## Magic

Harambe includes server-side `ffmpeg` conversion actions ("spells"). In the web interface, users with the `mage` permission are prompted when their selected files match a spell. Conversions run via `ffmpeg` and can be slow on large files without fast hardware.

File types ignored by single-file spells can be customized via `magic_image_ignore`, `magic_audio_ignore`, and `magic_video_ignore` in `config.toml`.

### Image Magic
Converts a single image to `.jpg`. Ignores `jpeg`/`jpg` and `gif` by default.

### Audio Magic
Converts a single audio file to `.mp3`. Ignores `mp3`, `ogg`, and `opus` by default.

### Video Magic
Converts a single video file to `.mp4` (`libx264` + `libmp3lame`). Ignores `mp4` and `webm` by default.

### Album Magic
Concatenates multiple audio files into a single `.mp3`.

### Visual Magic
Combines one or more images and one or more audio files into an `.mp4` video. Audio files are joined in order; images are shown as a slideshow in upload order, each for `visual_magic_image_seconds` (default `10`). The last image stays on screen until the audio ends, and extra images are dropped if the audio is shorter than the slideshow. Images of any size/aspect ratio are fitted into `visual_magic_width` x `visual_magic_height`, with empty space filled by a blurred copy of the image (`visual_magic_fill = "blur"`) or a solid `visual_magic_color` (`visual_magic_fill = "color"`).

### Gif Magic
Combines multiple non-GIF images into an animated `.gif`.

---

## Metadata

When `remove_metadata = true` (enabled by default), Harambe uses `exiftool` to strip metadata from uploaded files while preserving `orientation` and `rotation`.

Install `exiftool` on your system (`perl-image-exiftool` on Arch/Fedora, `libimage-exiftool-perl` on Debian/Ubuntu) for this to work.

---

## Two-Factor Authentication (OTP)

Harambe supports optional TOTP two-factor authentication (`pyotp` + `segno` SVG QR codes) with one-time backup codes and backup-code password recovery.

### Setup & Backup Codes

- Open **You -> Settings -> Account -> Two-Factor Auth** while logged in.
- The server generates a Base32 TOTP secret (stored temporarily in Redis for 10 minutes) and renders a high-contrast inline SVG QR code plus the manual key for any standard authenticator app (Aegis, Bitwarden, Google Authenticator, etc.).
- Entering a valid 6-digit code activates OTP and generates **8 one-time backup codes** (`XXXX-XXXX`), stored PBKDF2-hashed in SQLite and shown once with **Copy** and **Download** options.
- Once logged in, users can view remaining backup code counts, generate a fresh set of backup codes (invalidating unused old ones), or disable OTP directly from the same Settings dialog after confirming their current password.

### Two-Step Login

- Accounts with OTP enabled use a two-step web login: submitting a valid username and password at `/login` creates a short-lived Redis login challenge (5-minute TTL, max 5 wrong guesses, bound to the user's current password and OTP secret) and redirects to `/login/otp`.
- Step 2 accepts either a current 6-digit TOTP code (±30s window) or an unused backup code (consumed on use).
- Accepted TOTP codes are replay-protected per `(user, secret, 30s step)` in Redis so the same 6-digit code cannot be used twice.
- **API / CLI uploads** (`/api/<endpoint>`) remain username + password only and do not require OTP, so existing upload scripts continue to work.

### Password Recovery (`/recover`)

- Available from the **Recover** link on `/login` when both `otp_recover_enabled = true` (default) and `allow_password_edit = true`.
- Recovery requires a **one-time backup code** (6-digit TOTP codes are rejected so a peek at an unlocked authenticator app cannot reset a password) along with a dedicated 4-operand, 1-digit CAPTCHA.
- **Admin accounts are blocked** from self-service recovery — admins must reset passwords via the CLI or database directly.
- Failure responses are generic (`Invalid username or backup code`) so `/recover` does not reveal whether a username exists, is an admin, or has OTP enabled.
- On success, the password is updated (automatically invalidating all other active sessions and any pending `/login/otp` challenges), the backup code is consumed, and the user is redirected to `/login` with a 2-minute single-use OTP skip in the same browser session so they can enter and save their new password in one step.

### Admin Controls & Rate Limiting

- `/admin/users` includes a sortable/filterable **OTP** column (`Yes`/`No`). Admins can disable OTP for locked-out users from the bulk **Edit** menu (`OTP: Disable`) or by unchecking **OTP Enabled** on `/edit_user/<id>`.
- All OTP setup/management routes, `/login/otp`, and `/recover` are protected by Flask-Limiter route limits and fail-closed Redis auth-failure throttling, and return `Cache-Control: no-store` on sensitive payloads.

Example overrides in `server/config.toml`:

```toml
# Toggle OTP password recovery (also requires allow_password_edit = true)
otp_recover_enabled = true

# Tune recovery CAPTCHA (defaults: 4 target numbers, 1 digit each, 4 decoys)
recover_captcha_enabled = true
recover_captcha_items = 4
recover_captcha_digits = 1
recover_captcha_decoys = 4
```

---

## CAPTCHAs

Harambe uses self-hosted shape-selective sum CAPTCHAs backed by Redis (DB 1) to protect five web forms: **Login** (`/login`), **Registration** (`/register`), **Password Recovery** (`/recover`), **Contact** (`/contact`), and **Web Uploads** (`/`). Each puzzle randomly prompts **`Add the boxed numbers`** or **`Add the circled numbers`** inside the image and mixes target numbers with plain and opposite-shape decoys, breaking generic OCR-and-eval and single-shape CV solvers while staying quick for humans. API/CLI uploads (e.g., via `upload.sh`) are not gated by a CAPTCHA.

### How They Work

- **On-Demand Generation**: Visiting a page does not generate a CAPTCHA right away. When the user submits a form and client-side validation passes, the browser requests a puzzle from `POST /captcha` with the form's `purpose` (`login`, `register`, `recover`, `contact`, or `upload`), displays the puzzle image and answer box, and provides a **New puzzle** button to fetch another one.
- **Single-Use & Purpose-Bound**: Each puzzle is stored in Redis under a random key (`captcha_<32 hex chars>`) with the expected sum, creation timestamp, and `purpose`, expiring after `max_captcha_time` seconds (default `180`). On submission, the server verifies and consumes the key atomically (`GETDEL`) so puzzles cannot be reused or replayed across different forms (e.g., solving an easier login puzzle and submitting it to `/register`).
- **Endpoint Protection**: `POST /captcha` is rate-limited (`12/minute` per IP) and checks that the requested form is enabled (and for `upload`, that the user is logged in with `poster` permission). On login, recovery, and upload submissions, CAPTCHA verification runs before auth-failure and upload-RPM checks so mistyped answers do not consume rate-limit quotas.
- **Hot-Reloadable**: All CAPTCHA options reload at runtime from `server/config.toml`. If a CAPTCHA is disabled while a user already has the page open, `POST /captcha` responds with `enabled: false` and the form submits automatically without showing a puzzle.

### Configuration

`captcha_enabled` (default `true`) is the master toggle for all CAPTCHAs, and `max_captcha_time` (default `180`) sets how many seconds a puzzle stays valid. Each form has its own toggle, target count (`*_items`, `2`–`12`), digit count (`*_digits`, `1`–`6`, where `1` = `1`–`9`, `2` = `10`–`99`, etc.), and decoy count (`*_decoys`, `0`–`12`):

| Form | Toggle (`true`) | Targets (`*_items`) | Digits (`*_digits`) | Decoys (`*_decoys`) |
| --- | --- | --- | --- | --- |
| Login | `login_captcha_enabled` | `login_captcha_items` (`2`) | `login_captcha_digits` (`1`) | `login_captcha_decoys` (`3`) |
| Register | `register_captcha_enabled` | `register_captcha_items` (`4`) | `register_captcha_digits` (`1`) | `register_captcha_decoys` (`4`) |
| Recover | `recover_captcha_enabled` | `recover_captcha_items` (`4`) | `recover_captcha_digits` (`1`) | `recover_captcha_decoys` (`4`) |
| Contact | `contact_captcha_enabled` | `contact_captcha_items` (`3`) | `contact_captcha_digits` (`1`) | `contact_captcha_decoys` (`3`) |
| Upload | `upload_captcha_enabled` | `upload_captcha_items` (`2`) | `upload_captcha_digits` (`1`) | `upload_captcha_decoys` (`3`) |

Example overrides in `server/config.toml`:

```toml
# Disable all captchas globally
# captcha_enabled = false

# Or tune individual forms
upload_captcha_enabled = true
upload_captcha_items = 3
upload_captcha_digits = 1
upload_captcha_decoys = 3
register_captcha_items = 4
register_captcha_digits = 1
register_captcha_decoys = 4
max_captcha_time = 180
```

---

## Themes, Links & Custom Assets

### Themes
Harambe ships with multiple color themes in [server/themes/](server/themes/). Set the default theme with `theme = "blossom"` in `server/config.toml`. Users can also switch their own theme from the UI menu.

### Links
Custom links shown in the main page/menu can be defined in `server/config.toml`:

```toml
[[links]]
name = "FAQ"
url = "/pages/faq.html"
icon = "📚"
info = "Frequently asked questions"

[[links]]
name = "Recipes"
url = "/pages/recipes.html"
icon = "👽"
target = "_blank"
info = "Collection of favorite recipes"
```

`icon`, `target`, and `info` are optional (`target = "_blank"` opens in a new tab; `info` sets the tooltip shown in the Links menu, falling back to `url` when omitted). By default, custom links are prepended above the built-in default links (`custom_links_position = "top"`). Set `custom_links_position = "bottom"` to append them below the default links, or set `replace_links = true` in `server/config.toml` to replace the default links entirely when custom links are defined.

### Static Assets & Pages
- `server/static/info/` contains the built-in default/demo pages (`about.html`, `memorial.html`, `terms.html`, `privacy.html`, and `robots.txt`). Avoid editing these directly if you want clean git pulls.
- `server/static/pages/` is the default directory for custom HTML pages (served at `/pages/<path>`, and also reachable at `/static/pages/` when using the default folder). You can set `custom_pages_path` in `server/config.toml` to point to a directory outside the repository.
- The `/terms`, `/privacy`, and `/robots.txt` routes serve `server/static/info/terms.html`, `server/static/info/privacy.html`, and `server/static/info/robots.txt` by default, and will automatically serve overrides from `custom_pages_path` (or `server/static/pages/` when empty) if you place them there.
- Custom banners default to `server/static/img/custom_banners/` (falling back to `server/static/img/banners/` when empty), and custom favicons default to `server/static/img/custom_favicon.png` (falling back to `server/static/img/favicon.png`). You can point `custom_banners_path` (a directory) and `custom_favicon_path` (a file) in `server/config.toml` to paths inside or outside the repository.
- Banners on the upload page are tinted toward the active theme's accent color so they blend with any theme. Set `banner_tint = false` in `server/config.toml` to show them in their original colors. Banners keep their original colors on the default `theme`, since they're assumed to be made for it; set `banner_tint_all = true` to tint them on every theme, including the default one.
- Keep the `.gitkeep` files inside `server/static/assets/` and `server/static/pages/` intact.

---

## Database

Harambe uses an SQLite database at `server/database.sqlite3` with four tables: `posts`, `users`, `reactions`, and `messages`.

Run `venv/bin/python schema.py` to initialize the database or migrate schema updates after pulling new changes.

---

## Upload Script & API Auth

[upload.sh](upload.sh) provides a Fish shell function (`harambe_upload`) for uploading files or pastebins via `/api/<endpoint>`. The account used must have both the `poster` and `apiuser` permissions enabled (and `api_upload_enabled = true` in `server/config.toml`).

Edit `url`, `username`, `password`, and `endpoint` (matching `api_upload_endpoint` in `config.toml`) at the top of the script.

**API authentication & size limits**: `/api/<endpoint>` supports **HTTP Basic Auth** (`Authorization: Basic ...`, used by `upload.sh` via `curl --user`), allowing the server to verify credentials and enforce the user's exact `max_size` quota before reading or spooling the multipart body. Legacy form-field credentials (`username` and `password` in `multipart/form-data`) remain supported for older scripts, capped pre-parse at `max_size_user`.

**Script dependencies**: `fish`, `curl`, `file`, `zenity` (for `--prompt`), `notify-send`, and `xclip` (Xorg) or `wl-copy` (Wayland) for copying the resulting post URL to the clipboard.

### Options

| Flag | Description |
| --- | --- |
| `--prompt` | Opens `zenity` dialogs to enter a title and description. |
| `--zip` | Compresses uploaded file(s) into a zip archive on the server. |
| `--private` | Creates a private (unlisted) post (default). |
| `--public` | Creates a public post. |
| `--image-magic` | Applies Image Magic if applicable. |
| `--audio-magic` | Applies Audio Magic if applicable. |
| `--video-magic` | Applies Video Magic if applicable. |
| `--album-magic` | Applies Album Magic if applicable. |
| `--visual-magic` | Applies Visual Magic (images + audio slideshow video) if applicable. |
| `--gif-magic` | Applies Gif Magic if applicable. |
| `--pastebin TEXT` | Creates a text file from `TEXT` (can be repeated). |
| `--pastebin-filename NAME` | Sets the filename for the corresponding `--pastebin` entry. |

---

## Testing

Harambe includes an isolated `pytest` suite in [server/tests/](server/tests/) that runs against a temporary SQLite database, temporary upload/sample directories, and an in-memory Redis stand-in (it does not touch your live `database.sqlite3`, `files/`, or Redis instance).

Run the suite from the repository root:

```bash
./utils/test.sh
```

You can also pass `pytest` flags or specific test files directly:

```bash
./utils/test.sh -k auth
./utils/test.sh tests/test_uploads.py
```

`pytest` is included in the Nix dev shell (`nix develop`), or can be installed into `server/venv` (`venv/bin/pip install pytest`).

---

## Also

The reaction icons were an idea by `fourdrey`.

---

## License

Copyright (C) Merkoba

Harambe is dual-licensed:

- **Open source**: [GNU Affero General Public License v3.0](LICENSE) (`AGPL-3.0-only`). You may use, modify, and redistribute it under the AGPL's terms. Note that if you run a modified version as a network service, the AGPL requires you to offer that modified source code to the service's users.
- **Commercial**: If the AGPL's obligations don't fit your use case (for example, a closed-source fork or a hosted service whose modifications you can't publish), a separate commercial license is available. Contact Merkoba through [GitHub](https://github.com/Merkoba) to discuss terms.

Third-party components bundled in `server/static/` (e.g. Ruffle, Ace, Perfect Video Player) remain under their own licenses.
