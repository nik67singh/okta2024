import reflex as rx

config = rx.Config(
    app_name="tdi_portal",
    show_built_with_reflex=False,
    plugins=[
        rx.plugins.SitemapPlugin(),
        rx.plugins.TailwindV4Plugin(),
        # Indigo, not the default blue: white text on its solid buttons passes
        # WCAG AA (5.2:1; blue is 3.3:1). Slate is the gray tinted to match.
        rx.plugins.RadixThemesPlugin(theme=rx.theme(accent_color="indigo", gray_color="slate", radius="medium")),
    ]
)