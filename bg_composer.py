import streamlit as st
from rembg import remove
from PIL import Image, ImageOps
import numpy as np
from io import BytesIO
import os
import traceback
import time
from pathlib import Path

st.set_page_config(layout="wide", page_title="Image Background Remover + Composer")

st.caption("Enhanced from tyler-simons/BackgroundRemoval")
st.title("Remove Background & Add New One")
st.write(
    "Upload an image to remove its background, then pick a new background from the library or upload your own. "
    "Download the final composite."
)

# Config
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB
MAX_IMAGE_SIZE = 2000  # pixels
BACKGROUNDS_DIR = Path("backgrounds")
BACKGROUNDS_DIR.mkdir(exist_ok=True)

def convert_image(img, format="PNG"):
    buf = BytesIO()
    img.save(buf, format=format)
    return buf.getvalue()

def resize_image(image, max_size):
    width, height = image.size
    if width <= max_size and height <= max_size:
        return image
    if width > height:
        new_width = max_size
        new_height = int(height * (max_size / width))
    else:
        new_height = max_size
        new_width = int(width * (max_size / height))
    return image.resize((new_width, new_height), Image.LANCZOS)

@st.cache_data
def remove_background(image_bytes):
    try:
        image = Image.open(BytesIO(image_bytes)).convert("RGBA")
        resized = resize_image(image, MAX_IMAGE_SIZE)
        fixed = remove(resized)
        return resized, fixed  # return resized original so display scale matches
    except Exception as e:
        st.error(f"Error removing background: {str(e)}")
        return None, None

def composite_images(foreground: Image.Image, background: Image.Image, mode="showroom_fit", scale_pct=65, offset_x=0, offset_y=0):
    """Composite transparent foreground onto background."""
    fg = foreground.convert("RGBA")
    bg = background.convert("RGBA")

    if mode == "match_fg":
        # Resize background to match foreground size, then paste
        bg = bg.resize(fg.size, Image.LANCZOS)
        bg.paste(fg, (0, 0), fg)
        return bg.convert("RGB")

    elif mode == "center_fit":
        # Scale background to cover the foreground area, center the subject
        fg_w, fg_h = fg.size
        bg_w, bg_h = bg.size

        # Scale bg so it covers at least the fg dimensions
        scale = max(fg_w / bg_w, fg_h / bg_h)
        new_bg_w = int(bg_w * scale)
        new_bg_h = int(bg_h * scale)
        bg_resized = bg.resize((new_bg_w, new_bg_h), Image.LANCZOS)

        # Center crop or pad if needed, then paste fg centered
        left = (new_bg_w - fg_w) // 2
        top = (new_bg_h - fg_h) // 2
        canvas = bg_resized.crop((left, top, left + fg_w, top + fg_h))
        canvas.paste(fg, (0, 0), fg)
        return canvas.convert("RGB")

    elif mode == "showroom_fit":
        # Use background as full canvas. Scale car by percentage of showroom width
        # and place it near the bottom so it sits on the floor.
        canvas = bg.copy()
        bg_w, bg_h = canvas.size
        fg_w, fg_h = fg.size

        target_w = int(bg_w * (scale_pct / 100.0))
        scale = target_w / fg_w
        new_fg_w = target_w
        new_fg_h = int(fg_h * scale)
        fg_resized = fg.resize((new_fg_w, new_fg_h), Image.LANCZOS)

        # Position: centered horizontally, near bottom with a small margin, plus user offsets
        x = (bg_w - new_fg_w) // 2 + offset_x
        y = bg_h - new_fg_h - int(bg_h * 0.04) + offset_y  # 4% margin from bottom

        canvas.paste(fg_resized, (x, y), fg_resized)
        return canvas.convert("RGB")

    else:  # "stretch"
        bg = bg.resize(fg.size, Image.LANCZOS)
        bg.paste(fg, (0, 0), fg)
        return bg.convert("RGB")

def get_library_backgrounds():
    exts = {".jpg", ".jpeg", ".png", ".webp"}
    files = [f for f in BACKGROUNDS_DIR.iterdir() if f.suffix.lower() in exts and f.is_file()]
    return sorted(files)

# Sidebar
st.sidebar.header("Upload Subject")
my_upload = st.sidebar.file_uploader("Upload image to remove background", type=["png", "jpg", "jpeg"])

with st.sidebar.expander("ℹ️ Guidelines"):
    st.write("""
    - Max file size: 10MB
    - Large images auto-resized to 2000px
    - Put background images in the `backgrounds/` folder
    - Or upload a custom background below
    """)

# Main layout
col1, col2, col3 = st.columns(3)

if my_upload is not None:
    if my_upload.size > MAX_FILE_SIZE:
        st.error("File too large. Max 10MB.")
    else:
        with st.spinner("Removing background..."):
            original, fixed = remove_background(my_upload.getvalue())

        if fixed is not None:
            col1.subheader("Original")
            col1.image(original, use_container_width=True)

            col2.subheader("Background Removed")
            col2.image(fixed, use_container_width=True)

            # Background selection
            st.sidebar.header("Choose Background")

            library_bgs = get_library_backgrounds()
            bg_options = ["-- Upload custom --"] + [f.name for f in library_bgs]
            selected_bg_name = st.sidebar.selectbox("Library backgrounds", bg_options)

            custom_bg = None
            if selected_bg_name == "-- Upload custom --":
                custom_bg = st.sidebar.file_uploader("Or upload a background", type=["png", "jpg", "jpeg", "webp"])

            composite_mode = st.sidebar.selectbox(
                "Composite mode",
                ["showroom_fit", "center_fit", "match_fg", "stretch"],
                help="showroom_fit: scale car and place near bottom on showroom floor\ncenter_fit: scale bg to cover and center subject\nmatch_fg: stretch bg to exact subject size\nstretch: same as match_fg"
            )

            scale_pct = 65
            offset_x = 0
            offset_y = 0
            if composite_mode == "showroom_fit":
                scale_pct = st.sidebar.slider(
                    "Car size (% of showroom width)",
                    min_value=40,
                    max_value=90,
                    value=65,
                    step=1,
                    help="How wide the car appears relative to the showroom"
                )
                offset_x = st.sidebar.slider(
                    "Horizontal offset (px)",
                    min_value=-400,
                    max_value=400,
                    value=0,
                    step=1,
                    help="Shift the car left (-) or right (+)"
                )
                offset_y = st.sidebar.slider(
                    "Vertical offset (px)",
                    min_value=-300,
                    max_value=300,
                    value=0,
                    step=1,
                    help="Shift the car up (-) or down (+)"
                )

            background_img = None
            if selected_bg_name != "-- Upload custom --" and selected_bg_name:
                bg_path = BACKGROUNDS_DIR / selected_bg_name
                if bg_path.exists():
                    background_img = Image.open(bg_path)
            elif custom_bg is not None:
                background_img = Image.open(custom_bg)

            if background_img is not None:
                with st.spinner("Compositing..."):
                    result = composite_images(fixed, background_img, mode=composite_mode, scale_pct=scale_pct, offset_x=offset_x, offset_y=offset_y)

                col3.subheader("Final Result")
                col3.image(result, use_container_width=True)

                st.sidebar.download_button(
                    "Download Final Image",
                    convert_image(result, "PNG"),
                    "composite.png",
                    "image/png"
                )
            else:
                col3.info("Select or upload a background to see the composite.")

            # Also allow download of transparent version
            st.sidebar.download_button(
                "Download Transparent PNG",
                convert_image(fixed, "PNG"),
                "transparent.png",
                "image/png"
            )
else:
    st.info("Upload an image in the sidebar to get started.")
    st.write(f"Background library folder: `{BACKGROUNDS_DIR.absolute()}` — add images there to populate the library.")

# Footer
st.markdown("---")
st.caption("Powered by rembg + Streamlit. Drop background images into the backgrounds/ folder.")
