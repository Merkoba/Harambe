function harambe_upload
    argparse 'prompt' 'zip' 'private' 'public' 'image-magic' 'audio-magic' 'video-magic' 'album-magic' 'visual-magic' 'gif-magic' 'pastebin=+' 'pastebin-filename=+' 'h/help' -- $argv
    or return 1

    if set -ql _flag_help
        echo "Usage: harambe_upload [options] <file_path1> [file_path2 ...]"
        return 0
    end

    set -l url "https://domain.com"
    set -l username "user"
    set -l password "password"
    set -l endpoint "endpoint"
    set -l zip "off"
    set -l privacy "private"
    set -l image_magic "off"
    set -l audio_magic "off"
    set -l video_magic "off"
    set -l album_magic "off"
    set -l visual_magic "off"
    set -l gif_magic "off"

    set url (string trim -r -c '/' -- "$url")
    set endpoint (string replace -r '^/+' '' -- "$endpoint")
    set endpoint (string replace -r '^api/+' '' -- "$endpoint")

    if set -ql _flag_zip
        set zip "on"
    end

    if set -ql _flag_public
        set privacy "public"
    end

    if set -ql _flag_private
        set privacy "private"
    end

    if set -ql _flag_image_magic
        set image_magic "on"
    end

    if set -ql _flag_audio_magic
        set audio_magic "on"
    end

    if set -ql _flag_video_magic
        set video_magic "on"
    end

    if set -ql _flag_album_magic
        set album_magic "on"
    end

    if set -ql _flag_visual_magic
        set visual_magic "on"
    end

    if set -ql _flag_gif_magic
        set gif_magic "on"
    end

    set -l file_paths

    for arg in $argv
        set -l clean_arg $arg

        if string match -q 'file://*' -- "$clean_arg"
            set clean_arg (string replace -r '^file://' '' -- "$clean_arg" | string unescape --style=url)
        end

        set -l resolved (realpath -- "$clean_arg" 2>/dev/null)

        if test $status -ne 0; or not test -f "$resolved"
            echo "Error: File not found: $clean_arg" >&2
            return 1
        end

        set -a file_paths "$resolved"
    end

    if test -z "$url"
        echo "Error: URL is not set" >&2
        return 1
    end

    if test -z "$username"
        echo "Error: USERNAME is not set" >&2
        return 1
    end

    if test -z "$password"
        echo "Error: PASSWORD is not set" >&2
        return 1
    end

    if test -z "$endpoint"
        echo "Error: ENDPOINT is not set" >&2
        return 1
    end

    if test (count $file_paths) -eq 0; and not set -ql _flag_pastebin
        echo "Error: Content is not set" >&2
        return 1
    end

    set -l title ""
    set -l description ""

    if set -ql _flag_prompt
        set -l title_text "Enter a title:"
        set -l entry_text ""

        if test (count $file_paths) -eq 1
            set -l filename (path basename -- "$file_paths[1]")
            set title_text "Enter a title for the post:"
            set entry_text (string replace -r '\.[^.]*$' '' -- "$filename")
            set entry_text (string replace -ra '\(\d{1,2}\)' '' -- "$entry_text")
            set entry_text (string replace -ra '[_\-\.]' ' ' -- "$entry_text")
            set entry_text (string replace -ra '\s+' ' ' -- "$entry_text" | string trim)
        else if test (count $file_paths) -gt 1
            set title_text "Enter a title for these "(count $file_paths)" files:"
            set entry_text "Batch Upload"
        end

        set title (zenity --entry --title="Harambe Upload" --text="$title_text" --entry-text="$entry_text")
        if test $status -ne 0
            echo "User cancelled the input."
            return 1
        end

        set description (zenity --text-info --editable --title="Harambe Upload - Enter a description" --width=500 --height=300)
        if test $status -ne 0
            echo "User cancelled the input."
            return 1
        end

        set title (string join ' ' -- $title)
        set description (string join \n -- $description | string collect)
        test (count $title) -eq 0; and set title ""
        test (count $description) -eq 0; and set description ""
    end

    for file_path in $file_paths
        echo "Uploading: $file_path"
    end

    set -l curl_args

    for file_path in $file_paths
        set -l mime_type (file -bL --mime-type -- "$file_path")
        set -l filename (path basename -- "$file_path")
        set -l safe_file_path (string replace -a '\\' '\\\\' -- "$file_path" | string replace -a '"' '\\"')
        set -l safe_filename (string replace -a '\\' '\\\\' -- "$filename" | string replace -a '"' '\\"')
        set -a curl_args -F "file=@\"$safe_file_path\";type=$mime_type;filename=\"$safe_filename\""
    end

    if set -ql _flag_pastebin
        for i in (seq (count $_flag_pastebin))
            set -a curl_args --form-string "pastebin=$_flag_pastebin[$i]"

            set -l pfn ""
            if test (count $_flag_pastebin_filename) -ge $i
                set pfn "$_flag_pastebin_filename[$i]"
            end

            # Always emit a filename entry per pastebin so empty entries do not shift later indexes
            set -a curl_args --form-string "pastebin_filename=$pfn"
        end
    end

    # Authenticate via HTTP Basic Auth so the server checks credentials and
    # per-user upload limits before reading the multipart body
    set -a curl_args --user "$username:$password"
    set -a curl_args --form-string "title=$title"
    set -a curl_args --form-string "description=$description"
    set -a curl_args --form-string "zip=$zip"
    set -a curl_args --form-string "privacy=$privacy"
    set -a curl_args --form-string "image_magic=$image_magic"
    set -a curl_args --form-string "audio_magic=$audio_magic"
    set -a curl_args --form-string "video_magic=$video_magic"
    set -a curl_args --form-string "album_magic=$album_magic"
    set -a curl_args --form-string "visual_magic=$visual_magic"
    set -a curl_args --form-string "gif_magic=$gif_magic"

    # Use HTTP/1.1 and disable Expect: 100-continue to avoid Apache mod_http2
    # default 64 KiB upload window caps and 1s proxy startup stalls
    set -l response (curl --http1.1 -H "Expect:" -sS -w "\n%{http_code}" $curl_args "$url/api/$endpoint")
    set -l curl_status $status

    if test $curl_status -ne 0
        echo "Error: curl failed with exit code $curl_status" >&2
        return 1
    end

    set -l http_code $response[-1]
    set -l body ""

    if test (count $response) -gt 1
        set body (string join \n $response[1..-2])
    end

    if string match -qr '^\d+$' -- "$http_code"; and test "$http_code" -eq 200; and test -n "$body"; and not string match -q 'Error:*' -- "$body"; and test "$body" != "error"
        set -l full_url "$url/post/$body"

        if test "$XDG_SESSION_TYPE" = "wayland"; or set -q WAYLAND_DISPLAY
            echo -n "$full_url" | wl-copy
        else
            echo -n "$full_url" | xclip -selection clipboard
        end

        notify-send "Upload Complete" "$full_url"
        echo "$full_url"
    else
        if test -n "$body"
            echo "Upload failed (HTTP $http_code): $body" >&2
        else
            echo "Upload failed (HTTP $http_code)" >&2
        end
        return 1
    end
end