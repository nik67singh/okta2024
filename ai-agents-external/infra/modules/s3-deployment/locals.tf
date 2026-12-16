locals {
  # MIME type mappings for common file extensions
  mime_types = {
    ".html" = "text/html"
    ".htm"  = "text/html"
    ".css"  = "text/css"
    ".js"   = "application/javascript"
    ".mjs"  = "application/javascript"
    ".json" = "application/json"
    ".xml"  = "application/xml"
    ".txt"  = "text/plain"
    ".md"   = "text/markdown"

    # Images
    ".jpg"  = "image/jpeg"
    ".jpeg" = "image/jpeg"
    ".png"  = "image/png"
    ".gif"  = "image/gif"
    ".svg"  = "image/svg+xml"
    ".ico"  = "image/x-icon"
    ".webp" = "image/webp"
    ".avif" = "image/avif"

    # Fonts
    ".woff"  = "font/woff"
    ".woff2" = "font/woff2"
    ".ttf"   = "font/ttf"
    ".otf"   = "font/otf"
    ".eot"   = "application/vnd.ms-fontobject"

    # Media
    ".mp4"  = "video/mp4"
    ".webm" = "video/webm"
    ".mp3"  = "audio/mpeg"
    ".wav"  = "audio/wav"
    ".ogg"  = "audio/ogg"

    # Documents
    ".pdf" = "application/pdf"
    ".zip" = "application/zip"
    ".tar" = "application/x-tar"
    ".gz"  = "application/gzip"
  }
}
