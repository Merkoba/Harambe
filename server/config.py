from __future__ import annotations

# Standard
import copy
import tomllib
import time
import threading
from pathlib import Path
from dataclasses import dataclass
from typing import Any

# Libraries
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

# Modules
import utils
import icons


SERVER_DIR = Path(__file__).resolve().parent
RELOAD_DEBOUNCE_SECONDS = 0.15
config_lock = threading.RLock()


class FileChangeHandler(FileSystemEventHandler):
    def __init__(self, target_config: Config) -> None:
        self.config: Config = target_config
        self.path: Path = target_config.path.resolve()
        self.timer_lock: threading.Lock = threading.Lock()
        self.reload_timer: threading.Timer | None = None

    def matches(self, path: str | bytes) -> bool:
        """Return True if an event path refers to the watched config file."""

        if isinstance(path, bytes):
            path_str = path.decode("utf-8", errors="replace")
        else:
            path_str = path

        return Path(path_str).resolve() == self.path

    def do_reload(self) -> None:
        """Execute a debounced hot reload of the watched config file."""
        self.config.read(from_watcher=True)

    def schedule_reload(self) -> None:
        """Debounce rapid editor save events (truncate -> write -> close)."""

        with self.timer_lock:
            if self.reload_timer is not None:
                self.reload_timer.cancel()

            timer = threading.Timer(RELOAD_DEBOUNCE_SECONDS, self.do_reload)
            timer.daemon = True
            self.reload_timer = timer
            timer.start()

    def handle_path(self, event: Any, path: str | bytes) -> None:
        """Reload config when a file event targets the watched config path."""

        if (not event.is_directory) and self.matches(path):
            self.schedule_reload()

    def on_modified(self, event: Any) -> None:
        self.handle_path(event, event.src_path)

    def on_created(self, event: Any) -> None:
        self.handle_path(event, event.src_path)

    def on_closed(self, event: Any) -> None:
        self.handle_path(event, event.src_path)

    def on_moved(self, event: Any) -> None:
        # Handle atomic editor saves (write temp file, then rename over config.toml)
        self.handle_path(event, event.dest_path)


@dataclass
class Link:
    name: str
    url: str
    icon: str = ""
    target: str = "_self"
    info: str = ""


class Config:
    def __init__(self, main: bool = True) -> None:
        self.reference: Config | None

        if main:
            self.reference = Config(False)
        else:
            self.reference = None

        self.path: Path = SERVER_DIR / "config.toml"
        self.version: int = 0

        # List of links to show in the index page
        # Dict object: name, url, icon (optional), target (optional), info (optional)
        self.links: list[Link] = [
            Link(
                "About",
                "/static/info/about.html",
                "🛟",
                info="Learn about Harambe, shortcuts, and tips",
            ),
            Link(
                "Memorial",
                "/static/info/memorial.html",
                "🦍",
                info="A memorial tribute to Harambe",
            ),
            Link(
                "Terms of Service",
                "/terms",
                "📜",
                info="Read the site rules and terms of service",
            ),
            Link(
                "Privacy Policy",
                "/privacy",
                "🛡️",
                info="Learn how your data and privacy are handled",
            ),
            Link(
                "Contact",
                "/contact",
                "✉️",
                info="Send a message or abuse report to the site admins",
            ),
        ]

        # Replace default links with custom links instead of combining them
        self.replace_links: bool = False

        # Position of custom links relative to default links when replace_links is False
        # Accepted values: "top" or "bottom"
        self.custom_links_position: str = "top"

        # Read the theme files
        self.themes: dict[str, dict[str, Any]] = {}
        self.read_themes()

        # Fill the icons
        self.icons: dict[str, str] = {}
        self.media_icons: dict[str, str] = {}
        icons.fill(self)

        # Check server/themes/ to see all the theme names
        self.theme: str = "blossom"

        # Secret key for security
        # Make it a long random string
        self.app_key: str = "fixthis"

        # Send session cookies only over HTTPS (enable in production behind HTTPS)
        # Startup-only setting (requires server restart)
        self.secure_cookies: bool = False

        # Number of reverse proxies in front of the app (e.g. 1 for Apache/Nginx)
        # Set > 0 in production behind a proxy so rate limiting and auth throttling
        # see the real client IP instead of 127.0.0.1. Startup-only setting.
        self.proxy_count: int = 0

        # Let Apache (mod_xsendfile) serve files via the X-Sendfile header instead
        # of streaming them through Python/Gunicorn. Only enable when Apache has
        # `XSendFile on` and matching `XSendFilePath` entries. Startup-only setting.
        self.use_x_sendfile: bool = False

        # Allowed CORS origins (e.g. ["https://app.example.com"] or ["*"]).
        # Disabled by default so arbitrary websites cannot read LAN/private instances.
        # Startup-only setting (requires server restart).
        self.cors_origins: list[str] = []

        # The location to save the files
        # It can be outside the project folder
        self.files_dir: str = "files"

        # The location for video samplenail files
        # It can be outside the project folder
        self.samples_dir: str = "samples"

        # Directory for custom banner images (empty = server/static/img/custom_banners)
        # It can be outside the project folder
        self.custom_banners_path: str = ""

        # File path for a custom favicon (empty = server/static/img/custom_favicon.png)
        # It can be outside the project folder
        self.custom_favicon_path: str = ""

        # Directory for custom pages and legal/info overrides (empty = server/static/pages)
        # It can be outside the project folder
        self.custom_pages_path: str = ""

        # Default max size for users
        # You can admin them per case later
        # Low value in case public reigster is on
        self.max_size_user: int = 20

        # Port for the redis server
        # Redis is used for the limiter
        self.redis_port: int = 6379

        # Uppercase the post names
        # This is used to name the files
        self.uppercase_names: bool = False

        # Maximum number of posts to keep stored
        # After this the older posts will be deleted
        # The files are also deleted
        self.max_posts: int = 100_000

        # Maximum storage in GB
        # After this the older posts will be deleted
        self.max_storage: int = 20

        # Show the image in the web interface
        self.show_image: bool = True

        # Tint the upload page banners toward the active theme's accent color
        self.banner_tint: bool = False

        # Also tint banners when the default theme (config.theme) is active
        # When False, banners are assumed to be made for the default theme and keep their colors there
        self.banner_tint_all: bool = False

        # Default page size for the admin page
        self.admin_page_size: int = 50

        # Maximum page size allowed for the admin pages
        self.admin_max_page_size: int = 250

        # Length of the post name
        # Minimum is 10, maximum is 26
        self.post_name_length: int = 10

        # Requests per minute limit for most endpoints
        self.rate_limit: int = 60

        # Failed login attempts allowed per username in the auth window
        self.auth_fails_per_user: int = 5

        # Failed login attempts allowed per IP address in the auth window
        self.auth_fails_per_ip: int = 20

        # Window (in minutes) for counting failed login attempts
        self.auth_fail_window: int = 15

        # Font family for the web interface
        self.font_family: str = "sans-serif"

        # Maximum age for the files cache on the user's side
        # Keep this is a huge number to avoid reloading
        # Or a low number to force file reload more often
        self.max_age: int = 31536000

        # Show the max file size in the web interface
        self.show_max_size: bool = True

        # Enable a public page to list posts
        self.list_enabled: bool = True

        # List is private and requires being logged in
        self.list_private: bool = True

        # Default page size for the list page
        self.list_page_size: int = 50

        # Maximum page size allowed for the list pages
        self.list_max_page_size: int = 250

        # Maximum posts allowed in the public list page and /next navigation
        # Only affects public browsing (does not limit admins or a user's own history via You -> Browse/Explore)
        # If 0 it will allow showing all posts
        self.list_max_posts: int = 0

        # Maximum reactions allowed to be shown in the public list page
        # Only affects public listings (does not limit admins or a user's own history via You -> Browse)
        # If 0 it will allow showing all reactions
        self.list_max_reactions: int = 0

        # Allow admins to delete posts using the admin page or endpoints
        self.allow_delete: bool = True

        # The title of the main index page
        self.main_title: str = "Harambe"

        # Tooltip message to show on the main image
        self.image_tooltip: str = ""

        # The first part of image urls
        # For example 'file' in site.com/file/abc123.jpg
        self.file_path: str = "file"

        # Maximum length allowed for titles
        self.max_title_length: int = 280

        # Allow titles on post uploads
        self.allow_titles: bool = True

        # Enable uploads through the web interface
        self.web_upload_enabled: bool = True

        # Enable uploads through the API
        self.api_upload_enabled: bool = True

        # The endpoint for api uploads for your scripts
        # This should be relatively secret
        # site.com/api/upload
        self.api_upload_endpoint: str = "upload"

        # Max size in megabytes to consider files for media embeds
        # Make it 0 to allow any size
        # Text and markdown are read into memory and inlined into the post page,
        # so keep those limits small (larger text files are truncated)
        self.embed_max_size_image: int = 500
        self.embed_max_size_video: int = 500
        self.embed_max_size_audio: int = 500
        self.embed_max_size_flash: int = 500
        self.embed_max_size_text: int = 5
        self.embed_max_size_markdown: int = 5
        self.embed_max_size_pdf: int = 500

        # Users can edit their own posts
        self.allow_edit: bool = True

        # Allow or block media hotlinking
        self.allow_hotlinks: bool = True

        # Default requests per minute for uploads
        self.requests_per_minute: int = 2

        # Allow non-users to view posts and files
        self.public_posts: bool = True

        # Don't increment view if last view is within this delay in seconds
        self.view_delay: int = 1

        # Content of the description meta tag in the index
        self.description_upload: str = "Ask Harambe for your file to be uploaded"

        # Content of the description meta tag in posts
        self.description_post: str = "File kindly uploaded by Harambe"

        # Allow reactions in posts
        self.reactions_enabled: bool = True

        # Max length for text reactions
        self.max_reaction_length: int = 500

        # Max reactions a user can do
        self.max_user_reactions: int = 20

        # Max reactions allowed on a post
        self.post_reaction_limit: int = 250

        # Allow users to edit their name
        self.allow_name_edit: bool = True

        # Allow users to change their password
        self.allow_password_edit: bool = True

        # Default font size for all pages
        self.font_size: int = 18

        # Minimum font size in pixels
        self.min_font_size: int = 12

        # Maximum font size in pixels
        self.max_font_size: int = 42

        # Max length for user username
        self.max_user_username_length: int = 50

        # Min length for user passwords
        self.min_user_password_length: int = 3

        # Max length for user passwords
        self.max_user_password_length: int = 240

        # Max length for user name
        self.max_user_name_length: int = 30

        # Login page will be enabled
        self.login_enabled: bool = True

        # Enable backup-code password recovery on the login page (/recover)
        self.otp_recover_enabled: bool = True

        # Register page will be enabled
        self.register_enabled: bool = True

        # The max displayed length of names in posts
        self.max_post_name_length: int = 18

        # The max displayed length of names in reactions
        self.max_reaction_name_length: int = 18

        # The compression level for zip files
        # 1 is the fastest, 9 is the strongest (much slower for little gain)
        self.zip_level: int = 6

        # Allow files with the same hash
        self.allow_same_hash: bool = False

        # Max number of files to be uploaded at the same time
        self.max_upload_files: int = 100

        # Generate and use samples
        self.samples_enabled: bool = True

        # Width of samples
        self.sample_width: int = 1280

        # Height of samples
        self.sample_height: int = 720

        # Background color for samples
        self.sample_color: str = "black"

        # Compression quality for the jpg images
        # 2-31, lower is better quality
        self.sample_quality_image: int = 6

        # Compression quality for audio samples
        # 0-9, lower is better quality
        self.sample_quality_audio: int = 2

        # Max number of bytes to save for text files
        self.sample_text_bytes: int = 5_000

        # Max chars for zip samples
        self.sample_zip_chars: int = 1000

        # Max seconds a single sample ffmpeg/ffprobe command may run
        self.sample_timeout: int = 30

        # Threads each sample ffmpeg process may use (0 = all cores)
        self.sample_threads: int = 2

        # Max pixels (width * height) of a decoded frame for sample inputs
        self.sample_max_pixels: int = 50_000_000

        # Lifetime of a user login session in days
        self.session_days: int = 365

        # Max length for post marks
        self.max_mark_length: int = 20

        # Image quality for image magic
        # 1-31, where 1 is best
        self.image_magic_quality: int = 7

        # Minimum file size to apply image magic
        # If 0 it will apply to any file size
        self.image_magic_min_size: int = 0

        # Enable or disable image magic
        self.image_magic_enabled: bool = True

        # Quality for audio magic mp3
        # 0 is the highest VBR quality
        self.audio_magic_quality: int = 0

        # Enable or disable audio magic
        self.audio_magic_enabled: bool = True

        # Minimum file size to apply audio magic
        # If 0 it will apply to any file size
        self.audio_magic_min_size: int = 0

        # Quality for video magic mp3
        # Lower quality, faster encoding
        # Higher = lower quality
        self.video_magic_quality: int = 28

        # Quality for video magic audio
        # 0 is the highest VBR quality
        self.video_magic_audio_quality: int = 0

        # Enable or disable video magic
        self.video_magic_enabled: bool = True

        # Minimum file size to apply video magic
        # If 0 it will apply to any file size
        self.video_magic_min_size: int = 0

        # Quality for album magic mp3
        # 0 is the highest VBR quality
        self.album_magic_quality: int = 0

        # Enable or disable album magic
        self.album_magic_enabled: bool = True

        # Quality for album magic mp3
        # 0 is the highest VBR quality
        self.visual_magic_audio_quality: int = 0

        # Width for audio album magic
        self.visual_magic_width: int = 1920

        # Height for audio album magic
        self.visual_magic_height: int = 1080

        # Quality for album magic video
        # Lower quality, faster encoding
        # Higher = lower quality
        self.visual_magic_video_quality: int = 28

        # Background color for visual magic (used when visual_magic_fill is "color")
        self.visual_magic_color: str = "black"

        # Seconds each image is shown in visual magic slideshows
        # The last image stays on screen until the audio ends
        self.visual_magic_image_seconds: int = 10

        # How to fill empty space when an image doesn't match the video aspect ratio
        # "blur" uses a blurred, zoomed copy of the image, "color" uses visual_magic_color
        self.visual_magic_fill: str = "blur"

        # Enable or disable album magic
        self.visual_magic_enabled: bool = True

        # Enable or disable gif magic
        self.gif_magic_enabled: bool = True

        # Width for gif magic
        self.gif_magic_width: int = 640

        # Height for gif magic
        self.gif_magic_height: int = 480

        # Frames per second for gif magic
        self.gif_magic_fps: float = 1.25

        # Background color for gif magic
        self.gif_magic_color: str = "black"

        # Enable all kinds of magic
        self.magic_enabled: bool = True

        # Max seconds a single ffmpeg/ffprobe magic command may run
        self.magic_timeout: int = 600

        # Max number of magic jobs running at the same time
        self.magic_max_jobs: int = 2

        # Max seconds to wait for a free magic slot before failing
        self.magic_queue_timeout: int = 30

        # Threads each ffmpeg magic process may use (0 = all cores)
        self.magic_threads: int = 2

        # Max pixels (width * height) of a decoded frame for magic inputs
        self.magic_max_pixels: int = 50_000_000

        # Max output duration in seconds for visual magic
        self.visual_magic_max_duration: int = 60 * 60

        # Directory for magic temp files (empty = system default)
        # Use a disk-backed dir if /tmp is a tmpfs
        self.magic_temp_dir: str = ""

        # Show privacy options in the web interface
        self.show_privacy_select: bool = True

        # A code needed for registration
        # If empty string, no code is needed
        self.register_code: str = ""

        # Max files to list when reading uploaded archives
        self.max_archive_files: int = 20

        # Used to fill 'original' from title when empty
        # Used in post_procs.py
        self.original_title_length: int = 30

        # Show menu icons
        self.show_menu_icons: bool = True

        # Max captcha time in seconds before a captcha expires
        self.max_captcha_time: int = 180

        # Master toggle to enable or disable all captchas (login, registration, recover, contact, and upload)
        self.captcha_enabled: bool = True

        # Enable captcha for login (requires captcha_enabled = True)
        self.login_captcha_enabled: bool = True

        # Enable captcha for registration (requires captcha_enabled = True)
        self.register_captcha_enabled: bool = True

        # Enable captcha for OTP password recovery (requires captcha_enabled = True)
        self.recover_captcha_enabled: bool = True

        # Enable captcha for the contact form (requires captcha_enabled = True)
        self.contact_captcha_enabled: bool = True

        # Enable captcha for web uploads (requires captcha_enabled = True)
        self.upload_captcha_enabled: bool = True

        # Number of boxed/circled target numbers to sum in the captcha (minimum 2)
        self.login_captcha_items: int = 3
        self.register_captcha_items: int = 4
        self.recover_captcha_items: int = 4
        self.contact_captcha_items: int = 3
        self.upload_captcha_items: int = 2

        # Number of digits per captcha number (1 -> 1-9, 2 -> 10-99, etc.)
        self.login_captcha_digits: int = 1
        self.register_captcha_digits: int = 1
        self.recover_captcha_digits: int = 1
        self.contact_captcha_digits: int = 1
        self.upload_captcha_digits: int = 1

        # Number of decoy numbers mixed into the captcha (0-12)
        self.login_captcha_decoys: int = 3
        self.register_captcha_decoys: int = 4
        self.recover_captcha_decoys: int = 4
        self.contact_captcha_decoys: int = 3
        self.upload_captcha_decoys: int = 3

        # Enable the pastebin feature
        self.pastebin_enabled: bool = True

        # Max length for text uploads
        self.max_pastebin_length: int = 100_000

        # Max url length when making url files
        self.max_url_length: int = 1_000

        # Key for the YouTube API
        self.youtube_key: str = ""

        # Fetch title and thumbnail from YouTube
        self.fetch_youtube: bool = True

        # Fetch URL for title
        self.fetch_url: bool = True

        # Cache duration in seconds for fetched URL info in Redis (0 to disable)
        self.url_cache_time: int = 86400

        # Allow descriptions in the web interface
        self.allow_descriptions: bool = True

        # Max length for descriptions
        self.max_description_length: int = 50_000

        # Max visible characters for post descriptions before showing a "Show More" button (0 to disable)
        self.max_description_preview: int = 500

        # Max visible lines for post descriptions before showing a "Show More" button (0 to disable)
        self.max_description_preview_lines: int = 10

        # Max filename length
        self.max_filename_length: int = 100

        # Allow same URL posts
        self.allow_same_value: bool = False

        # Hide the file info in posts in some cases
        self.dynamic_file_info: bool = True

        # Allow same talk: title/description
        self.allow_same_talk: bool = False

        # Remove metadata from files
        self.remove_metadata: bool = True

        # Mark private posts URLs
        self.mark_private_posts: bool = False

        # Mark for private posts
        self.private_posts_mark: str = "priv"

        # Default title for posts
        self.default_title: str = "Untitled"

        # Don't consider these types of files for image magic
        self.magic_image_ignore: list[str] = [
            "jpeg",
        ]

        # Don't consider these types of files for audio magic
        self.magic_audio_ignore: list[str] = [
            "mpeg",
            "ogg",
            "opus",
        ]

        # Don't consider these types of files for video magic
        self.magic_video_ignore: list[str] = [
            "mp4",
            "webm",
        ]

        # Default lister permission when adding a user
        self.default_lister: bool = False

        # Default poster permission when adding a user
        self.default_poster: bool = True

        # Default reacter permission when adding a user
        self.default_reacter: bool = True

        # Default mage permission when adding a user
        self.default_mage: bool = False

        # Default apiuser permission when adding a user
        self.default_apiuser: bool = False

        # Default privacy for post uploads by listers
        self.default_privacy_lister: str = "private"

        # Default privacy for post uploads by non listers
        self.default_privacy_non_lister: str = "private"

        # Show Links in the main menu
        self.show_links: bool = True

        # Enable the random overview for rolls
        self.show_overview: bool = True

        # Enable the public contact form (/contact)
        self.contact_enabled: bool = True

        # Optional contact email address shown on the contact form
        self.contact_email: str = ""

        # Maximum number of messages kept in the admin inbox (0 for unlimited)
        self.inbox_max_messages: int = 10_000

        # Minimum length for contact form message body
        self.contact_min_message_length: int = 10

        # Maximum length for contact form message body
        self.contact_max_message_length: int = 5_000

        # Maximum length for contact form subject
        self.contact_max_subject_length: int = 150

        # Maximum length for contact form reply info (email or handle)
        self.contact_max_contact_length: int = 150

        # Maximum contact form submissions allowed per IP per hour
        self.contact_rate_limit_hour: int = 5

    # --- Methods ---

    def get_max_storage(self) -> int:
        return self.max_storage * 1_000_000_000

    def get_post_name_length(self) -> int:
        return max(min(self.post_name_length, 26), 10)

    def get_active_theme(self) -> tuple[str, dict[str, Any]]:
        """Return the active theme key and dict, falling back to default if missing."""

        if self.theme in self.themes:
            return self.theme, self.themes[self.theme]

        default_theme = self.reference.theme if self.reference else "blossom"

        if default_theme in self.themes:
            return default_theme, self.themes[default_theme]

        if self.themes:
            first_key = next(iter(self.themes))
            return first_key, self.themes[first_key]

        return self.theme, {}

    def read(self, *, from_watcher: bool = False) -> None:
        def defvalue(name: str) -> Any:
            return copy.deepcopy(getattr(self.reference, name))

        def set_value(c: dict[str, Any], name: str) -> None:
            default_val = defvalue(name)

            if name not in c:
                setattr(self, name, default_val)
                return

            val = c[name]

            # Validate TOML value type against the default (bool is a subclass of int).
            if isinstance(default_val, bool):
                valid = isinstance(val, bool)
            elif isinstance(default_val, int):
                valid = isinstance(val, int) and (not isinstance(val, bool))
            elif isinstance(default_val, float):
                valid = isinstance(val, (int, float)) and (not isinstance(val, bool))

                if valid:
                    val = float(val)
            elif isinstance(default_val, list):
                valid = isinstance(val, list) and all(
                    isinstance(item, str) for item in val
                )
            else:
                valid = isinstance(val, type(default_val))

            if valid:
                setattr(self, name, val)
            else:
                utils.error(
                    f"Invalid config value type for '{name}': expected {type(default_val).__name__}"
                )

                setattr(self, name, default_val)

        with config_lock:
            if not self.path.is_file():
                return

            try:
                raw = self.path.read_bytes()
            except Exception as e:
                utils.error(e)
                return

            # Editors that truncate in place briefly produce a 0-byte file;
            # keep current settings instead of resetting everything to defaults.
            if from_watcher and (not raw.strip()):
                return

            try:
                c = tomllib.loads(raw.decode("utf-8"))
            except Exception as e:
                utils.error(e)
                return

            # Get all instance attributes that don't start with underscore and aren't methods/properties
            config_attrs = [
                attr
                for attr in dir(self)
                if not attr.startswith("_")
                and not callable(getattr(self, attr))
                and attr
                not in (
                    "links",
                    "reference",
                    "path",
                    "themes",
                    "icons",
                    "media_icons",
                    "version",
                )
            ]

            # Automatically set values for all config attributes
            for attr in config_attrs:
                set_value(c, attr)

            links_position = self.custom_links_position.strip().lower()

            if links_position in ("top", "bottom"):
                self.custom_links_position = links_position
            else:
                utils.error(
                    "Invalid config value for 'custom_links_position': expected 'top' or 'bottom'"
                )

                self.custom_links_position = defvalue("custom_links_position")

            # Links
            raw_links = c.get("links", [])

            if not isinstance(raw_links, list):
                utils.error("Invalid links config: links must be a list")
            else:
                try:
                    custom_links = [
                        Link(
                            name=str(link["name"]),
                            url=str(link["url"]),
                            icon=str(link.get("icon", "")),
                            target=str(link.get("target", "_self")),
                            info=str(link.get("info", "")),
                        )
                        for link in raw_links
                    ]
                except Exception as e:
                    utils.error(f"Invalid links config: {e}")
                else:
                    if custom_links:
                        if self.replace_links:
                            self.links = custom_links
                        elif self.custom_links_position == "top":
                            self.links = custom_links + defvalue("links")
                        else:
                            self.links = defvalue("links") + custom_links
                    else:
                        self.links = defvalue("links")

            self.version += 1

    def read_themes(self) -> None:
        themes_dir = Path(__file__).parent / "themes"
        theme_files = sorted(themes_dir.glob("*.toml"))

        for theme_path in theme_files:
            key = theme_path.stem

            try:
                with theme_path.open("rb") as f:
                    theme_data = tomllib.load(f)
                    self.themes[key] = theme_data
            except Exception as e:
                utils.error(
                    f"Warning: Could not load theme file {theme_path.name}: {e}"
                )


# Fill it later
config = Config()


def start_observer() -> None:
    event_handler = FileChangeHandler(config)
    observer = Observer()

    observer.schedule(
        event_handler,
        path=str(event_handler.path.parent),
        recursive=False,
    )

    observer.start()

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        observer.stop()

    observer.join()


# Fill the config object
config.read()

# Start the observer to check for config file changes
# This makes it possible to change things without restarting the server
observer_thread = threading.Thread(target=start_observer, daemon=True)
observer_thread.start()
