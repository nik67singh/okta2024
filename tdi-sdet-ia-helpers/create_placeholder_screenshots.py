#!/usr/bin/env python3
"""Create placeholder screenshots for demo purposes."""

from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError as e:
    print("❌ ERROR: Pillow (PIL) is not installed.")
    print("")
    print("This script requires the Pillow library to create placeholder images.")
    print("")
    print("To install Pillow, run:")
    print("  pip install Pillow")
    print("")
    print("Or add 'Pillow' to requirements.txt and run:")
    print("  pip install -r requirements.txt")
    print("")
    raise SystemExit(1) from e

def create_placeholder_screenshot(
    output_path: Path,
    label: str,
    status: str = "info",
    width: int = 1920,
    height: int = 1080
):
    """Create a placeholder screenshot with text."""

    # Colors based on status
    colors = {
        'success': ('#d4edda', '#155724', '#28a745'),
        'failed': ('#f8d7da', '#721c24', '#dc3545'),
        'info': ('#d1ecf1', '#0c5460', '#17a2b8'),
        'waiting': ('#fff3cd', '#856404', '#ffc107')
    }

    bg_color, text_color, border_color = colors.get(status, colors['info'])

    # Create image
    img = Image.new('RGB', (width, height), color=bg_color)
    draw = ImageDraw.Draw(img)

    # Draw border
    border_width = 10
    draw.rectangle(
        [(border_width, border_width), (width - border_width, height - border_width)],
        outline=border_color,
        width=border_width * 2
    )

    # Try to use a font, fallback to default
    try:
        # Try different common font paths
        font_paths = [
            "/System/Library/Fonts/Helvetica.ttc",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "arial.ttf"
        ]
        font = None
        for font_path in font_paths:
            try:
                font = ImageFont.truetype(font_path, 60)
                break
            except:
                continue

        if not font:
            font = ImageFont.load_default()
    except:
        font = ImageFont.load_default()

    # Draw centered text
    text_lines = [
        "📸 Screenshot Placeholder",
        "",
        label,
        "",
        "This is a demo placeholder.",
        "Real screenshots will appear here",
        "when tests run with Playwright."
    ]

    y_offset = height // 3
    for line in text_lines:
        bbox = draw.textbbox((0, 0), line, font=font)
        text_width = bbox[2] - bbox[0]
        x = (width - text_width) // 2
        draw.text((x, y_offset), line, fill=text_color, font=font)
        y_offset += 80

    # Save
    output_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(output_path)
    print(f"Created: {output_path.name}")


if __name__ == "__main__":
    screenshots_dir = Path("reports/screenshots")

    # Test 1: Success case
    test1_screenshots = [
        ("test_401k_prior_contributions_form_01_initial_state.png", "01. Initial State", "info"),
        ("test_401k_prior_contributions_form_02_landing_page.png", "02. Landing Page", "info"),
        ("test_401k_prior_contributions_form_03_chat_input_found.png", "03. Chat Input Found", "success"),
        ("test_401k_prior_contributions_form_04_prompt_entered.png", "04. Prompt Entered", "info"),
        ("test_401k_prior_contributions_form_05_prompt_submitted.png", "05. Prompt Submitted", "waiting"),
        ("test_401k_prior_contributions_form_08_final_response.png", "08. Final Response - TICKET CREATED", "success"),
        ("test_401k_prior_contributions_form_10_SUCCESS.png", "✅ TEST PASSED - Ticket Created", "success"),
        ("test_401k_prior_contributions_form_99_final_state.png", "99. Final State", "success"),
    ]

    # Test 2: Failure case
    test2_screenshots = [
        ("test_bonus_inquiry_01_initial_state.png", "01. Initial State", "info"),
        ("test_bonus_inquiry_02_landing_page.png", "02. Landing Page", "info"),
        ("test_bonus_inquiry_04_prompt_entered.png", "04. Prompt Entered", "info"),
        ("test_bonus_inquiry_08_final_response.png", "08. Final Response - NO TICKET", "failed"),
        ("test_bonus_inquiry_10_FAILED.png", "❌ TEST FAILED - No Ticket Created", "failed"),
        ("test_bonus_inquiry_99_final_state.png", "99. Final State (Failed)", "failed"),
    ]

    print("Creating placeholder screenshots...")
    print("=" * 60)

    for filename, label, status in test1_screenshots:
        create_placeholder_screenshot(
            screenshots_dir / filename,
            label,
            status
        )

    print()
    for filename, label, status in test2_screenshots:
        create_placeholder_screenshot(
            screenshots_dir / filename,
            label,
            status
        )

    print("=" * 60)
    print("✅ All placeholder screenshots created!")
    print(f"Location: {screenshots_dir.absolute()}")
