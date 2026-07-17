#!/usr/bin/env python3
"""
Image Gallery Generator - GUI version with progress bar
Scans selected directory and all subdirectories, creates an HTML gallery page with tabs
"""

import os
import sys
import html
import json
import time
from pathlib import Path
from collections import defaultdict
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

try:
    from PIL import Image, ImageOps
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

# =========================
# Web-ready image settings
# =========================

# Name of the folder (created inside the selected root folder) that holds
# the resized, faster-loading copies of every image.
WEB_READY_DIRNAME = "web_ready"

# Formats we know how to resize/recompress with Pillow. Anything else
# (animated GIFs, SVGs) is left alone and the original is used as-is for
# both "web ready" and "full size" modes.
RESIZABLE_EXTS = {'.jpg', '.jpeg', '.png', '.bmp', '.webp'}

# =========================
# Core logic (your original code, unchanged)
# =========================

def format_folder_name(folder_path):
    """Convert folder path to tab name (remove underscores, title case, show relative path)"""
    # Convert to string and format (folder_path is already a relative path string)
    path_str = str(folder_path).replace("\\", " / ")  # Handle Windows backslashes
    return path_str.replace("_", " ").title()

def get_image_extensions():
    """Return supported image extensions"""
    return {'.jpg', '.jpeg', '.png', '.gif', '.webp', '.bmp', '.svg'}

def scan_folders_recursive(root_path, exclude_dirname=WEB_READY_DIRNAME):
    """Recursively scan all subdirectories for images"""
    folders_data = defaultdict(list)
    root_path = Path(root_path)
    
    if not root_path.exists():
        print(f"Path not found: {root_path}")
        return folders_data
    
    # Walk through all directories recursively
    for folder_path in sorted(root_path.rglob('*')):
        rel_parts = folder_path.relative_to(root_path).parts
        if folder_path.is_dir() and not any(part.startswith('.') for part in folder_path.parts) \
                and (not rel_parts or rel_parts[0] != exclude_dirname):
            # Scan for images in this folder
            images = []
            for file in sorted(folder_path.iterdir()):
                if file.is_file() and file.suffix.lower() in get_image_extensions():
                    # Store relative path from root
                    rel_image_path = str(file.relative_to(root_path)).replace("\\", "/")
                    images.append(rel_image_path)
            
            if images:
                # Store with folder path as key for HTML id
                folder_key = str(folder_path.relative_to(root_path)).replace("\\", "/")
                folders_data[folder_key] = images
    
    return folders_data

def build_web_ready_images(root_path, folders_data, max_dimension=1600, jpeg_quality=82,
                            web_ready_dirname=WEB_READY_DIRNAME, progress_callback=None):
    """
    Create a mirrored "web_ready" folder next to the original images, containing
    resized/recompressed copies that load much faster in the browser.

    Returns a dict mapping each original relative image path -> the relative path
    that should be used for the "web ready" version (falls back to the original
    path for formats we don't touch, like .gif/.svg, or if Pillow isn't installed).
    """
    root_path = Path(root_path)
    web_root = root_path / web_ready_dirname
    web_map = {}

    all_images = [img for images in folders_data.values() for img in images]
    total = len(all_images)
    done = 0

    for rel_image in all_images:
        done += 1
        src_path = root_path / rel_image
        ext = src_path.suffix.lower()

        if not PIL_AVAILABLE or ext not in RESIZABLE_EXTS:
            # Can't/shouldn't resize this one - use the original for both modes.
            web_map[rel_image] = rel_image
        else:
            dst_path = web_root / rel_image
            web_rel = (Path(web_ready_dirname) / rel_image).as_posix()
            try:
                need_regen = True
                if dst_path.exists():
                    try:
                        if dst_path.stat().st_mtime >= src_path.stat().st_mtime:
                            need_regen = False
                    except OSError:
                        pass

                if need_regen:
                    dst_path.parent.mkdir(parents=True, exist_ok=True)
                    with Image.open(src_path) as im:
                        im = ImageOps.exif_transpose(im)
                        width, height = im.size
                        scale = min(1.0, max_dimension / float(max(width, height)))
                        if scale < 1.0:
                            new_size = (max(1, int(width * scale)), max(1, int(height * scale)))
                            im = im.resize(new_size, Image.LANCZOS)

                        if ext in ('.jpg', '.jpeg'):
                            if im.mode in ('RGBA', 'P', 'LA'):
                                im = im.convert('RGB')
                            im.save(dst_path, 'JPEG', quality=jpeg_quality, optimize=True)
                        elif ext == '.png':
                            im.save(dst_path, 'PNG', optimize=True)
                        elif ext == '.webp':
                            im.save(dst_path, 'WEBP', quality=jpeg_quality)
                        elif ext == '.bmp':
                            im.save(dst_path, 'BMP')
                        else:
                            im.save(dst_path)

                web_map[rel_image] = web_rel
            except Exception as e:
                print(f"Warning: couldn't create web-ready copy of {rel_image}: {e}")
                web_map[rel_image] = rel_image

        if progress_callback and (done % 3 == 0 or done == total):
            progress_callback(done, total)

    return web_map


def generate_html(folders_data, output_path, web_map=None):
    """Generate the HTML gallery page"""
    web_map = web_map or {}
    folder_entries = []
    mosaic_images = []
    for index, (folder_name, images) in enumerate(folders_data.items()):
        entry = {
            "id": f"folder-{index}",
            "folder_name": folder_name,
            "tab_name": format_folder_name(folder_name),
            "images": sorted(images),
        }
        folder_entries.append(entry)

    max_mosaic = 14
    max_mosaic_pool = 48
    mosaic_pool = []
    image_rows = [entry["images"] for entry in folder_entries if entry["images"]]
    row_index = 0
    while len(mosaic_pool) < max_mosaic_pool and image_rows:
        next_rows = []
        for row in image_rows:
            if row_index < len(row):
                mosaic_pool.append(row[row_index])
                if len(mosaic_pool) >= max_mosaic_pool:
                    break
            if row_index + 1 < len(row):
                next_rows.append(row)
        image_rows = next_rows
        row_index += 1
    mosaic_images = mosaic_pool[:max_mosaic]
    
    html_content = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Image Gallery</title>
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }
        
        body {
            font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, sans-serif;
            background: #000000;
            min-height: 100vh;
            padding: 20px;
            color: #e8e8e8;
        }
        
        .container {
            max-width: 1400px;
            margin: 0 auto;
            background: rgba(32, 32, 32, 0.7);
            backdrop-filter: blur(20px);
            border-radius: 16px;
            border: 1px solid rgba(255, 255, 255, 0.1);
            box-shadow: 0 8px 32px rgba(0, 0, 0, 0.5);
            overflow: hidden;
        }
        
        .header {
            position: relative;
            min-height: 300px;
            background: #111111;
            color: white;
            padding: 0;
            border-bottom: 1px solid rgba(255, 255, 255, 0.1);
            overflow: hidden;
        }
        
        .hero-mosaic {
            display: grid;
            grid-template-columns: repeat(7, 1fr);
            grid-auto-rows: 105px;
            gap: 4px;
            opacity: 0.78;
        }
        
        .hero-tile {
            overflow: hidden;
            background: #222;
        }
        
        .hero-tile:nth-child(1),
        .hero-tile:nth-child(8) {
            grid-column: span 2;
            grid-row: span 2;
        }
        
        .hero-tile:nth-child(5),
        .hero-tile:nth-child(11) {
            grid-column: span 2;
        }
        
        .hero-tile img {
            width: 100%;
            height: 100%;
            display: block;
            object-fit: cover;
        }
        
        .hero-overlay {
            position: absolute;
            inset: 0;
            display: flex;
            flex-direction: column;
            justify-content: flex-end;
            padding: 32px;
            background: linear-gradient(to top, rgba(0, 0, 0, 0.82), rgba(0, 0, 0, 0.15) 62%, rgba(0, 0, 0, 0.35));
            pointer-events: none;
        }
        
        .header h1 {
            font-size: 2.6em;
            margin-bottom: 8px;
            font-weight: 500;
            letter-spacing: 0;
        }
        
        .header p {
            color: #a0a0a0;
            font-size: 0.95em;
            font-weight: 300;
        }
        
        @media (max-width: 768px) {
            .header {
                min-height: 240px;
            }
            .hero-mosaic {
                grid-template-columns: repeat(4, 1fr);
                grid-auto-rows: 78px;
            }
            .hero-overlay {
                padding: 22px;
            }
            .header h1 {
                font-size: 2em;
            }
        }
        
        .mode-bar {
            display: flex;
            align-items: center;
            justify-content: space-between;
            flex-wrap: wrap;
            gap: 10px;
            padding: 10px 20px;
            background: rgba(0, 120, 212, 0.08);
            border-bottom: 1px solid rgba(255, 255, 255, 0.1);
        }
        
        .mode-label {
            font-size: 0.85em;
            color: #a0a0a0;
        }
        
        .mode-label strong {
            color: #0078d4;
        }
        
        .mode-buttons {
            display: flex;
            gap: 8px;
        }
        
        .mode-btn {
            background: rgba(255, 255, 255, 0.05);
            border: 1px solid rgba(255, 255, 255, 0.15);
            color: #a0a0a0;
            padding: 6px 14px;
            border-radius: 20px;
            cursor: pointer;
            font-size: 0.85em;
            transition: all 0.2s ease;
        }
        
        .mode-btn:hover {
            color: #e8e8e8;
            border-color: rgba(0, 120, 212, 0.5);
        }
        
        .mode-btn.active {
            background: rgba(0, 120, 212, 0.25);
            border-color: rgba(0, 120, 212, 0.7);
            color: #0078d4;
            font-weight: 500;
        }
        
        .tabs {
            display: flex;
            flex-wrap: wrap;
            gap: 0;
            border-bottom: 1px solid rgba(255, 255, 255, 0.1);
            background: rgba(45, 45, 45, 0.5);
            padding: 0 20px;
            max-height: 200px;
            overflow-y: auto;
            backdrop-filter: blur(5px);
        }
        
        .tab-button {
            padding: 12px 20px;
            border: none;
            background: none;
            cursor: pointer;
            font-size: 0.95em;
            font-weight: 400;
            color: #a0a0a0;
            border-bottom: 2px solid transparent;
            transition: all 0.25s ease;
            white-space: nowrap;
        }
        
        .tab-button:hover {
            color: #0078d4;
            background: rgba(255, 255, 255, 0.05);
        }
        
        .tab-button.active {
            color: #0078d4;
            border-bottom-color: #0078d4;
        }
        
        .tab-content {
            display: none;
            padding: 30px 20px;
            animation: fadeIn 0.3s ease;
        }
        
        .tab-content.active {
            display: block;
        }
        
        .folder-title {
            font-size: 1.2em;
            color: #0078d4;
            margin-bottom: 20px;
            font-weight: 400;
            letter-spacing: -0.3px;
        }
        
        .gallery {
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(250px, 1fr));
            gap: 20px;
            animation: fadeIn 0.3s ease;
        }
        
        @media (max-width: 1200px) {
            .gallery {
                grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
            }
        }
        
        @media (max-width: 768px) {
            .gallery {
                grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
            }
        }
        
        .gallery-item {
            position: relative;
            overflow: hidden;
            border-radius: 12px;
            background: rgba(60, 60, 60, 0.5);
            aspect-ratio: 1;
            cursor: pointer;
            transition: transform 0.2s ease, box-shadow 0.2s ease, border-color 0.2s ease;
            box-shadow: 0 4px 16px rgba(0, 0, 0, 0.3);
            border: 1px solid rgba(255, 255, 255, 0.08);
        }
        
        .gallery-item:hover {
            transform: translateY(-4px);
            box-shadow: 0 8px 24px rgba(0, 120, 212, 0.3);
            border-color: rgba(0, 120, 212, 0.4);
        }
        
        .gallery-item img {
            width: 100%;
            height: 100%;
            object-fit: cover;
            display: block;
        }
        
        .gallery-item-info {
            position: absolute;
            bottom: 0;
            left: 0;
            right: 0;
            background: linear-gradient(to top, rgba(0,0,0,0.8), transparent);
            color: white;
            padding: 10px;
            font-size: 0.85em;
            opacity: 0;
            transition: opacity 0.3s ease;
            overflow: hidden;
            text-overflow: ellipsis;
            white-space: nowrap;
        }
        
        .gallery-item:hover .gallery-item-info {
            opacity: 1;
        }
        
        /* Modal */
        .modal {
            display: none;
            position: fixed;
            z-index: 1000;
            left: 0;
            top: 0;
            width: 100%;
            height: 100%;
            background: rgba(0, 0, 0, 0.95);
            backdrop-filter: blur(5px);
        }
        
        .modal.active {
            display: flex;
            align-items: center;
            justify-content: center;
        }
        
        .modal-content {
            position: relative;
            max-width: 92%;
            max-height: 90vh;
            display: flex;
            align-items: center;
            justify-content: center;
        }
        
        .modal-wrapper {
            display: flex;
            flex-direction: column;
            width: min(100%, 1500px);
            height: min(100%, 90vh);
            max-height: 90vh;
            background: rgba(32, 32, 32, 0.7);
            backdrop-filter: blur(20px);
            border-radius: 16px;
            border: 1px solid rgba(255, 255, 255, 0.1);
            overflow: hidden;
        }
        
        .modal-controls-top {
            display: flex;
            justify-content: space-between;
            align-items: center;
            padding: 15px 20px;
            background: rgba(51, 51, 51, 0.5);
            border-bottom: 1px solid rgba(255, 255, 255, 0.1);
            flex-shrink: 0;
        }
        
        .modal-main-area {
            display: flex;
            align-items: center;
            justify-content: center;
            flex: 1;
            gap: 20px;
            padding: 14px 28px;
            overflow: hidden;
        }
        
        .modal-close {
            color: #a0a0a0;
            font-size: 1.1em;
            font-weight: 300;
            cursor: pointer;
            transition: color 0.2s ease;
            background: rgba(0, 120, 212, 0.2);
            border: 1px solid rgba(0, 120, 212, 0.4);
            border-radius: 8px;
            min-width: 40px;
            height: 40px;
            display: flex;
            align-items: center;
            justify-content: center;
            line-height: 1;
        }
        
        .modal-close:hover {
            color: #0078d4;
            background: rgba(0, 120, 212, 0.4);
            border-color: rgba(0, 120, 212, 0.7);
        }
        
        .modal-image-wrapper {
            display: flex;
            align-items: center;
            justify-content: center;
            flex: 1;
            position: relative;
            overflow: hidden;
            min-width: 0;
            min-height: 0;
            max-height: 74vh;
        }
        
        .modal-img {
            max-width: 92%;
            max-height: 70vh;
            object-fit: contain;
            transition: transform 0.1s ease;
            cursor: grab;
        }
        
        .modal-img.grabbing {
            cursor: grabbing;
        }
        
        .zoom-indicator {
            position: absolute;
            top: 60px;
            right: 20px;
            background: rgba(0, 0, 0, 0.6);
            color: #0078d4;
            padding: 8px 12px;
            border-radius: 6px;
            font-size: 0.85em;
            backdrop-filter: blur(10px);
            border: 1px solid rgba(255, 255, 255, 0.1);
            opacity: 0;
            transition: opacity 0.2s ease;
        }
        
        .zoom-indicator.visible {
            opacity: 1;
        }
        
        .modal-controls-top {
            position: absolute;
            top: 20px;
            left: 20px;
            right: 20px;
            display: flex;
            justify-content: space-between;
            z-index: 10;
        }
        
        .controls-left, .controls-right {
            display: flex;
            gap: 10px;
        }
        
        .modal-controls-bottom {
            position: relative;
            bottom: auto;
            left: auto;
            right: auto;
            display: flex;
            justify-content: space-between;
            align-items: center;
            padding: 15px 20px;
            background: rgba(51, 51, 51, 0.5);
            border-top: 1px solid rgba(255, 255, 255, 0.1);
            gap: 20px;
            flex-shrink: 0;
            z-index: 10;
        }
        
        .controls-bottom-left, .controls-bottom-center, .controls-bottom-right {
            display: flex;
            gap: 10px;
            align-items: center;
        }
        
        .control-btn {
            background: rgba(0, 120, 212, 0.2);
            border: 1px solid rgba(0, 120, 212, 0.4);
            color: #0078d4;
            font-size: 1.1em;
            padding: 10px 12px;
            cursor: pointer;
            border-radius: 8px;
            transition: all 0.2s ease;
            display: flex;
            align-items: center;
            justify-content: center;
            min-width: 40px;
            height: 40px;
        }
        
        .control-btn:hover {
            background: rgba(0, 120, 212, 0.4);
            border-color: rgba(0, 120, 212, 0.7);
            transform: scale(1.05);
        }
        
        .control-btn:active {
            transform: scale(0.95);
        }
        
        .favorite-btn.starred {
            color: #ffd700;
            border-color: rgba(255, 215, 0, 0.5);
        }
        
        .slideshow-speed {
            background: rgba(0, 120, 212, 0.2);
            border: 1px solid rgba(0, 120, 212, 0.4);
            color: #0078d4;
            padding: 8px 10px;
            border-radius: 6px;
            cursor: pointer;
            font-size: 0.9em;
            font-family: 'Segoe UI', sans-serif;
        }
        
        .slideshow-speed:hover {
            background: rgba(0, 120, 212, 0.4);
            border-color: rgba(0, 120, 212, 0.7);
        }
        
        .slideshow-speed option {
            background: #2a2a2a;
            color: #e8e8e8;
        }
        
        .modal-nav {
            background: rgba(0, 120, 212, 0.2);
            border: 1px solid rgba(0, 120, 212, 0.4);
            color: #0078d4;
            font-size: 32px;
            padding: 15px 20px;
            cursor: pointer;
            border-radius: 8px;
            transition: all 0.2s ease;
            margin: 0 20px;
            font-weight: 300;
            display: flex;
            align-items: center;
            justify-content: center;
        }
        
        .modal-nav:hover {
            background: rgba(0, 120, 212, 0.4);
            border-color: rgba(0, 120, 212, 0.7);
            transform: scale(1.1);
        }
        
        .modal-nav:active {
            transform: scale(0.95);
        }
        
        .modal-counter {
            color: #a0a0a0;
            font-size: 0.9em;
            background: rgba(0, 0, 0, 0.5);
            padding: 8px 12px;
            border-radius: 6px;
            backdrop-filter: blur(10px);
            border: 1px solid rgba(255, 255, 255, 0.1);
        }
        
        .modal-filename {
            color: #a0a0a0;
            font-size: 0.85em;
            background: rgba(0, 0, 0, 0.5);
            padding: 8px 12px;
            border-radius: 6px;
            backdrop-filter: blur(10px);
            border: 1px solid rgba(255, 255, 255, 0.1);
            max-width: 250px;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }
        
        .image-info-panel {
            position: absolute;
            top: 70px;
            left: 20px;
            background: rgba(0, 0, 0, 0.6);
            padding: 12px 16px;
            border-radius: 8px;
            backdrop-filter: blur(10px);
            border: 1px solid rgba(255, 255, 255, 0.1);
            display: flex;
            gap: 20px;
            font-size: 0.85em;
            opacity: 0;
            transition: opacity 0.2s ease;
            pointer-events: none;
        }
        
        .image-info-panel.visible {
            opacity: 1;
        }
        
        .info-item {
            display: flex;
            gap: 8px;
        }
        
        .info-label {
            color: #a0a0a0;
        }
        
        .info-value {
            color: #0078d4;
            font-weight: 500;
        }
        
        .thumbnail-strip {
            width: 100%;
            height: 70px;
            background: rgba(0, 0, 0, 0.3);
            border-top: 1px solid rgba(255, 255, 255, 0.1);
            padding: 8px 15px;
            display: flex;
            gap: 8px;
            overflow-x: auto;
            flex-shrink: 0;
            overflow-y: hidden;
        }
        
        .thumbnail-strip.visible {
            opacity: 1;
            pointer-events: auto;
        }
        
        .thumbnail {
            width: 60px;
            height: 60px;
            border-radius: 4px;
            cursor: pointer;
            border: 2px solid rgba(255, 255, 255, 0.2);
            overflow: hidden;
            flex-shrink: 0;
            transition: all 0.2s ease;
        }
        
        .thumbnail:hover {
            border-color: rgba(0, 120, 212, 0.6);
            transform: scale(1.05);
        }
        
        .thumbnail.active {
            border-color: #0078d4;
            box-shadow: 0 0 10px rgba(0, 120, 212, 0.5);
        }
        
        .thumbnail img {
            width: 100%;
            height: 100%;
            object-fit: cover;
        }
        
        /* Fullscreen styles */
        .modal:-webkit-full-screen {
            width: 100%;
            height: 100%;
        }
        
        .modal:-moz-full-screen {
            width: 100%;
            height: 100%;
        }
        
        .modal:fullscreen {
            width: 100%;
            height: 100%;
        }
        
        /* CSS-only fullscreen fallback (iOS Safari doesn't support the native
           Fullscreen API on non-video elements) - maximizes the viewer within
           the browser viewport, chrome/address bar included. */
        .modal.pseudo-fullscreen .modal-content {
            max-width: 100%;
            max-height: 100%;
        }
        
        .modal.pseudo-fullscreen .modal-wrapper {
            width: 100vw;
            height: 100vh;
            max-height: 100vh;
            border-radius: 0;
        }
        
        .modal.pseudo-fullscreen .modal-img {
            max-height: 78vh;
        }
        
        @keyframes fadeIn {
            from {
                opacity: 0;
            }
            to {
                opacity: 1;
            }
        }
        
        .empty-message {
            text-align: center;
            padding: 40px;
            color: #999;
            font-size: 1.1em;
        }
        
        /* Mobile / narrow screens: give the image viewer as much room as possible.
           Nav arrows become small overlays on the edges instead of taking up
           their own flex columns, and the control bars shrink and wrap. */
        @media (max-width: 700px) {
            .modal-content {
                max-width: 100%;
                max-height: 100%;
            }
            
            .modal-wrapper {
                width: 100%;
                height: 100%;
                max-height: 100%;
                border-radius: 0;
            }
            
            .modal-main-area {
                position: relative;
                gap: 0;
                padding: 4px;
            }
            
            .modal-image-wrapper {
                width: 100%;
                max-height: none;
            }
            
            .modal-img {
                max-width: 96%;
                max-height: 62vh;
                transition: max-height 0.2s ease;
            }
            
            /* Controls start hidden on phones so the photo gets the screen -
               tapping the image toggles them back on. */
            .modal-wrapper.chrome-hidden .modal-controls-top,
            .modal-wrapper.chrome-hidden .modal-nav {
                opacity: 0;
                pointer-events: none;
            }
            
            .modal-wrapper.chrome-hidden .modal-controls-bottom,
            .modal-wrapper.chrome-hidden .thumbnail-strip {
                display: none;
            }
            
            .modal-wrapper.chrome-hidden .modal-close {
                opacity: 0.35;
            }
            
            .modal-wrapper.chrome-hidden .modal-img {
                max-height: 88vh;
            }
            
            .modal-controls-top, .modal-nav, .modal-close {
                transition: opacity 0.2s ease;
            }
            
            .modal-nav {
                position: absolute;
                top: 50%;
                transform: translateY(-50%);
                z-index: 6;
                width: 40px;
                height: 40px;
                min-width: 40px;
                margin: 0;
                padding: 0;
                font-size: 20px;
                opacity: 0.6;
            }
            
            .modal-nav:active {
                opacity: 1;
            }
            
            .modal-prev {
                left: 4px;
            }
            
            .modal-next {
                right: 4px;
            }
            
            .modal-controls-top {
                top: 8px;
                left: 8px;
                right: 8px;
            }
            
            .control-btn {
                min-width: 34px;
                height: 34px;
                font-size: 0.95em;
                padding: 6px 8px;
            }
            
            .modal-controls-bottom {
                flex-wrap: wrap;
                justify-content: center;
                padding: 8px 10px;
                gap: 8px;
            }
            
            .controls-bottom-left, .controls-bottom-center, .controls-bottom-right {
                gap: 6px;
            }
            
            .modal-filename {
                display: none;
            }
            
            .thumbnail-strip {
                height: 54px;
                padding: 6px 10px;
            }
            
            .thumbnail {
                width: 44px;
                height: 44px;
            }
            
            .image-info-panel {
                top: 56px;
                left: 8px;
                font-size: 0.75em;
                padding: 8px 10px;
                gap: 12px;
            }
        }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <div class="hero-mosaic" id="heroMosaic">
"""

    if mosaic_images:
        for image in mosaic_images:
            image_name = image.split('/')[-1]
            hero_src = web_map.get(image, image)
            html_content += f'                <div class="hero-tile"><img src="{html.escape(hero_src, quote=True)}" alt="{html.escape(image_name, quote=True)}" loading="eager"></div>\n'
    else:
        html_content += '                <div class="hero-tile"></div>\n'

    mosaic_pool_json = json.dumps([web_map.get(image, image) for image in mosaic_pool])

    html_content += f"""            </div>
            <script>
                // Pick a different random set of photos for the mosaic each time the page loads.
                (function() {{
                    var pool = {mosaic_pool_json};
                    var tiles = document.querySelectorAll('#heroMosaic .hero-tile img');
                    if (pool.length > 0 && tiles.length > 0) {{
                        for (var i = pool.length - 1; i > 0; i--) {{
                            var j = Math.floor(Math.random() * (i + 1));
                            var tmp = pool[i]; pool[i] = pool[j]; pool[j] = tmp;
                        }}
                        tiles.forEach(function(img, idx) {{
                            if (pool[idx]) {{
                                img.src = pool[idx];
                                img.alt = pool[idx].split('/').pop();
                            }}
                        }});
                    }}
                }})();
            </script>
            <div class="hero-overlay">
                <h1>Image Gallery</h1>
                <p>Select a folder below to browse the collection.</p>
            </div>
        </div>

        <div class="mode-bar">
            <span class="mode-label">Viewing: <strong id="modeLabelText">Web-Ready (faster)</strong></span>
            <div class="mode-buttons">
                <button id="modeWebBtn" class="mode-btn active" onclick="setDisplayMode('web')">⚡ Web Ready</button>
                <button id="modeFullBtn" class="mode-btn" onclick="setDisplayMode('full')">🖼️ Full Size</button>
            </div>
        </div>
        
        <div class="tabs">
"""
    
    # Add tab buttons
    for i, entry in enumerate(folder_entries):
        tab_name = entry["tab_name"]
        folder_id = entry["id"]
        active_class = "active" if i == 0 else ""
        html_content += f'            <button class="tab-button {active_class}" onclick=\'showTab(event, {json.dumps(folder_id)})\'>{html.escape(tab_name)}</button>\n'
    
    html_content += """        </div>
        
"""
    
    # Add tab content
    for i, entry in enumerate(folder_entries):
        images = entry["images"]
        folder_id = entry["id"]
        active_class = "active" if i == 0 else ""
        tab_name = entry["tab_name"]
        
        html_content += f'        <div id="{folder_id}" class="tab-content {active_class}">\n'
        html_content += f'            <div class="folder-title">{html.escape(tab_name)}</div>\n'
        html_content += '            <div class="gallery">\n'
        
        for image in images:
            image_name = image.split('/')[-1]
            full_attr = html.escape(image, quote=True)
            web_attr = html.escape(web_map.get(image, image), quote=True)
            image_name_attr = html.escape(image_name, quote=True)
            html_content += f'''                <div class="gallery-item" data-full-src="{full_attr}" data-web-src="{web_attr}" onclick="openModal(this)">
                    <img src="{web_attr}" data-full-src="{full_attr}" data-web-src="{web_attr}" alt="{image_name_attr}" loading="lazy">
                    <div class="gallery-item-info">{html.escape(image_name)}</div>
                </div>
'''
        
        html_content += '            </div>\n'
        html_content += '        </div>\n'
    
    html_content += """
    </div>
    
    <div id="imageModal" class="modal">
        <div class="modal-wrapper">
            <!-- Top Controls -->
            <div class="modal-controls-top">
                <div class="controls-left">
                    <button class="control-btn" id="modalModeBtn" onclick="toggleModalDisplayMode()" title="Switch to Full Size (W)">⚡</button>
                    <button class="control-btn" onclick="toggleFullscreen()" title="Fullscreen (F)">⛶</button>
                </div>
                <div class="controls-right">
                    <button class="control-btn" onclick="downloadImage()" title="Download (D)">💾</button>
                    <button class="control-btn favorite-btn" onclick="toggleFavorite()" title="Favorite (★)" id="favoriteBtn">☆</button>
                    <span class="modal-close" onclick="closeModal()" title="Close (Esc)">✕</span>
                </div>
            </div>
            
            <!-- Main Image Area -->
            <div class="modal-main-area">
                <button class="modal-nav modal-prev" onclick="previousImage()" title="Previous (←)">❮</button>
                <div class="modal-image-wrapper">
                    <img id="modalImage" class="modal-img" src="" alt="">
                    <div class="zoom-indicator" id="zoomIndicator">100%</div>
                </div>
                <button class="modal-nav modal-next" onclick="nextImage()" title="Next (→)">❯</button>
            </div>
            
            <!-- Thumbnail Strip -->
            <div class="thumbnail-strip" id="thumbnailStrip"></div>
            
            <!-- Bottom Controls -->
            <div class="modal-controls-bottom">
                <div class="controls-bottom-left">
                    <button class="control-btn" onclick="rotateImageLeft()" title="Rotate Left (Q)">↲</button>
                    <button class="control-btn" onclick="rotateImageRight()" title="Rotate Right (R)">↳</button>
                    <button class="control-btn" onclick="decreaseZoom()" title="Zoom Out (-)">−</button>
                    <button class="control-btn" onclick="increaseZoom()" title="Zoom In (+)">+</button>
                    <button class="control-btn" onclick="resetZoom()" title="Reset Zoom (0)">⟲</button>
                </div>
                <div class="controls-bottom-center">
                    <button class="control-btn" id="slideshowBtn" onclick="toggleSlideshow()" title="Slideshow (Space)">▶</button>
                    <select id="slideshowSpeed" class="slideshow-speed" onchange="updateSlideshowSpeed()">
                        <option value="3000">3s</option>
                        <option value="5000" selected>5s</option>
                        <option value="10000">10s</option>
                    </select>
                </div>
                <div class="controls-bottom-right">
                    <div class="modal-counter" id="imageCounter">0 / 0</div>
                    <div class="modal-filename" id="imageFilename"></div>
                </div>
            </div>
            
            <!-- Image Info Panel -->
            <div class="image-info-panel" id="imageInfoPanel">
                <div class="info-item">
                    <span class="info-label">Size:</span>
                    <span class="info-value" id="infoSize">-</span>
                </div>
                <div class="info-item">
                    <span class="info-label">Dimensions:</span>
                    <span class="info-value" id="infoDimensions">-</span>
                </div>
            </div>
        </div>
    </div>
    
    <script>
        let allImages = [];
        let currentImageIndex = -1;
        let currentZoom = 82;
        let currentRotation = 0;
        let slideshowActive = false;
        let slideshowInterval = null;
        let slideshowSpeed = 5000;
        let touchStartX = 0;
        let favorites = JSON.parse(localStorage.getItem('favoriteImages')) || [];
        let displayMode = localStorage.getItem('galleryDisplayMode') || 'web';
        let modalHistoryPushed = false;
        let pseudoFullscreen = false;
        let mobileControlsHidden = false;
        
        function isMobileLayout() {
            return window.matchMedia('(max-width: 700px)').matches;
        }
        
        function toggleMobileControls() {
            if (!isMobileLayout()) return;
            const wrapper = document.querySelector('.modal-wrapper');
            if (!wrapper) return;
            mobileControlsHidden = !mobileControlsHidden;
            wrapper.classList.toggle('chrome-hidden', mobileControlsHidden);
        }
        
        // Collect images from the active folder only, so modal navigation stays in the selected tab.
        function initializeImages(scopeElement) {
            const scope = scopeElement || document.querySelector('.tab-content.active') || document;
            const galleryItems = scope.querySelectorAll('.gallery-item');
            allImages = [];
            galleryItems.forEach(item => {
                allImages.push({
                    full: item.dataset.fullSrc,
                    web: item.dataset.webSrc || item.dataset.fullSrc
                });
            });
        }
        
        function getDisplaySrc(entry) {
            if (!entry) return '';
            return displayMode === 'full' ? entry.full : entry.web;
        }
        
        // Switches every image on the page (and the open modal, if any) between
        // the fast "web ready" copies and the full-size originals.
        function applyDisplayModeToImages(root) {
            const scope = root || document;
            scope.querySelectorAll('img[data-full-src]').forEach(img => {
                const target = displayMode === 'full' ? img.dataset.fullSrc : img.dataset.webSrc;
                if (target && img.getAttribute('src') !== target) {
                    img.src = target;
                }
            });
        }
        
        function setDisplayMode(mode) {
            displayMode = mode;
            localStorage.setItem('galleryDisplayMode', mode);
            updateModeUI();
            applyDisplayModeToImages(document);
            if (currentImageIndex !== -1) {
                updateImage();
            }
        }
        
        function toggleModalDisplayMode() {
            setDisplayMode(displayMode === 'full' ? 'web' : 'full');
        }
        
        function updateModeUI() {
            const webBtn = document.getElementById('modeWebBtn');
            const fullBtn = document.getElementById('modeFullBtn');
            const label = document.getElementById('modeLabelText');
            const modalBtn = document.getElementById('modalModeBtn');
            if (webBtn) webBtn.classList.toggle('active', displayMode === 'web');
            if (fullBtn) fullBtn.classList.toggle('active', displayMode === 'full');
            if (label) label.textContent = displayMode === 'full' ? 'Full Size (original quality)' : 'Web-Ready (faster)';
            if (modalBtn) {
                modalBtn.textContent = displayMode === 'full' ? '🖼️' : '⚡';
                modalBtn.title = displayMode === 'full' ? 'Switch to Web-Ready (W)' : 'Switch to Full Size (W)';
            }
        }
        
        function showTab(evt, folderId) {
            const tabContents = document.querySelectorAll('.tab-content');
            tabContents.forEach(tab => tab.classList.remove('active'));
            
            const buttons = document.querySelectorAll('.tab-button');
            buttons.forEach(btn => btn.classList.remove('active'));
            
            const selectedTab = document.getElementById(folderId);
            if (!selectedTab) return;
            selectedTab.classList.add('active');
            evt.currentTarget.classList.add('active');
            
            initializeImages(selectedTab);
            applyDisplayModeToImages(selectedTab);
        }
        
        function openModal(source) {
            const modal = document.getElementById('imageModal');
            const item = typeof source === 'string'
                ? Array.from(document.querySelectorAll('.gallery-item')).find(candidate => candidate.dataset.fullSrc === source)
                : source;
            const activeTab = item ? item.closest('.tab-content') : document.querySelector('.tab-content.active');
            const imagePath = item ? item.dataset.fullSrc : source;
            
            initializeImages(activeTab);
            currentImageIndex = allImages.findIndex(entry => entry.full === imagePath);
            if (currentImageIndex === -1) {
                currentImageIndex = 0;
            }
            
            modal.classList.add('active');
            
            const wrapper = document.querySelector('.modal-wrapper');
            mobileControlsHidden = isMobileLayout();
            if (wrapper) {
                wrapper.classList.toggle('chrome-hidden', mobileControlsHidden);
            }
            
            resetZoom();
            currentRotation = 0;
            updateImage();
            
            document.body.style.overflow = 'hidden';
            
            // So the phone/browser "back" button or swipe-back gesture closes the
            // viewer instead of navigating away from the gallery page entirely.
            if (!modalHistoryPushed) {
                history.pushState({ galleryModal: true }, '');
                modalHistoryPushed = true;
            }
        }
        
        // Actually hides the modal. Called either directly (no history entry to
        // unwind) or via the popstate handler after the back button/gesture fires.
        function hideModalUI() {
            const modal = document.getElementById('imageModal');
            modal.classList.remove('active');
            modal.classList.remove('pseudo-fullscreen');
            pseudoFullscreen = false;
            const wrapper = document.querySelector('.modal-wrapper');
            if (wrapper) wrapper.classList.remove('chrome-hidden');
            mobileControlsHidden = false;
            currentImageIndex = -1;
            stopSlideshow();
            document.body.style.overflow = '';
        }
        
        function closeModal() {
            const modal = document.getElementById('imageModal');
            if (!modal.classList.contains('active')) return;
            if (modalHistoryPushed) {
                // Unwind the history entry we pushed on open; the popstate
                // listener below will actually hide the modal.
                history.back();
            } else {
                hideModalUI();
            }
        }
        
        window.addEventListener('popstate', function() {
            if (modalHistoryPushed) {
                modalHistoryPushed = false;
                hideModalUI();
            }
        });
        
        function previousImage() {
            if (allImages.length === 0) return;
            currentImageIndex = (currentImageIndex - 1 + allImages.length) % allImages.length;
            resetZoom();
            currentRotation = 0;
            updateImage();
        }
        
        function nextImage() {
            if (allImages.length === 0) return;
            currentImageIndex = (currentImageIndex + 1) % allImages.length;
            resetZoom();
            currentRotation = 0;
            updateImage();
        }
        
        function updateImage() {
            const modalImg = document.getElementById('modalImage');
            const entry = allImages[currentImageIndex];
            modalImg.src = getDisplaySrc(entry);
            modalImg.style.transform = `scale(${currentZoom / 100}) rotate(${currentRotation}deg)`;
            updateCounter();
            updateFilename();
            updateFavoriteButton();
            updateThumbnailStrip();
            loadImageInfo();
        }
        
        function updateCounter() {
            const counter = document.getElementById('imageCounter');
            counter.textContent = `${currentImageIndex + 1} / ${allImages.length}`;
        }
        
        function updateFilename() {
            const filename = document.getElementById('imageFilename');
            if (currentImageIndex >= 0 && currentImageIndex < allImages.length) {
                const fullPath = allImages[currentImageIndex].full;
                const name = fullPath.split('/').pop();
                filename.textContent = name;
            }
        }
        
        function increaseZoom() {
            currentZoom = Math.min(300, currentZoom + 10);
            updateZoomDisplay();
        }
        
        function decreaseZoom() {
            currentZoom = Math.max(50, currentZoom - 10);
            updateZoomDisplay();
        }
        
        function resetZoom() {
            currentZoom = 82;
            updateZoomDisplay();
        }
        
        function updateZoomDisplay() {
            const modalImg = document.getElementById('modalImage');
            modalImg.style.transform = `scale(${currentZoom / 100}) rotate(${currentRotation}deg)`;
            const indicator = document.getElementById('zoomIndicator');
            indicator.textContent = currentZoom + '%';
            indicator.classList.add('visible');
            setTimeout(() => indicator.classList.remove('visible'), 2000);
        }
        
        function rotateImageLeft() {
            currentRotation = (currentRotation - 90 + 360) % 360;
            updateImage();
        }
        
        function rotateImageRight() {
            currentRotation = (currentRotation + 90) % 360;
            updateImage();
        }
        
        function toggleSlideshow() {
            if (slideshowActive) {
                stopSlideshow();
            } else {
                startSlideshow();
            }
        }
        
        function startSlideshow() {
            slideshowActive = true;
            const btn = document.getElementById('slideshowBtn');
            btn.textContent = '⏸';
            btn.style.background = 'rgba(0, 200, 100, 0.3)';
            btn.style.borderColor = 'rgba(0, 200, 100, 0.6)';
            btn.style.color = '#00c864';
            
            slideshowInterval = setInterval(() => {
                nextImage();
            }, slideshowSpeed);
        }
        
        function stopSlideshow() {
            slideshowActive = false;
            const btn = document.getElementById('slideshowBtn');
            btn.textContent = '▶';
            btn.style.background = 'rgba(0, 120, 212, 0.2)';
            btn.style.borderColor = 'rgba(0, 120, 212, 0.4)';
            btn.style.color = '#0078d4';
            
            if (slideshowInterval) {
                clearInterval(slideshowInterval);
                slideshowInterval = null;
            }
        }
        
        function updateSlideshowSpeed() {
            const speedSelect = document.getElementById('slideshowSpeed');
            slideshowSpeed = parseInt(speedSelect.value);
            if (slideshowActive) {
                stopSlideshow();
                startSlideshow();
            }
        }
        
        function toggleFullscreen() {
            const modal = document.getElementById('imageModal');
            const isNativeFullscreen = !!(document.fullscreenElement || document.webkitFullscreenElement || document.mozFullScreenElement);
            
            if (isNativeFullscreen) {
                try {
                    if (document.exitFullscreen) {
                        document.exitFullscreen();
                    } else if (document.webkitExitFullscreen) {
                        document.webkitExitFullscreen();
                    } else if (document.mozCancelFullScreen) {
                        document.mozCancelFullScreen();
                    }
                } catch (e) { /* ignore */ }
                return;
            }
            
            // Try the real Fullscreen API first (hides the browser chrome on
            // Android/desktop). Not supported on iOS Safari for non-video
            // elements, so we also always toggle a CSS-only fallback that
            // works everywhere, including iOS.
            let nativeAttempted = false;
            try {
                if (modal.requestFullscreen) {
                    nativeAttempted = true;
                    modal.requestFullscreen().catch(() => {});
                } else if (modal.webkitRequestFullscreen) {
                    nativeAttempted = true;
                    modal.webkitRequestFullscreen();
                } else if (modal.mozRequestFullScreen) {
                    nativeAttempted = true;
                    modal.mozRequestFullScreen();
                }
            } catch (e) { /* ignore, fall back below */ }
            
            if (!nativeAttempted) {
                pseudoFullscreen = !pseudoFullscreen;
                modal.classList.toggle('pseudo-fullscreen', pseudoFullscreen);
            }
        }
        
        function downloadImage() {
            // Always download the full-size original, regardless of the current viewing mode.
            const entry = allImages[currentImageIndex];
            if (!entry) return;
            const link = document.createElement('a');
            link.href = entry.full;
            link.download = entry.full.split('/').pop();
            document.body.appendChild(link);
            link.click();
            document.body.removeChild(link);
        }
        
        function toggleFavorite() {
            const entry = allImages[currentImageIndex];
            if (!entry) return;
            const imagePath = entry.full;
            const index = favorites.indexOf(imagePath);
            if (index > -1) {
                favorites.splice(index, 1);
            } else {
                favorites.push(imagePath);
            }
            localStorage.setItem('favoriteImages', JSON.stringify(favorites));
            updateFavoriteButton();
        }
        
        function updateFavoriteButton() {
            const btn = document.getElementById('favoriteBtn');
            const entry = allImages[currentImageIndex];
            if (entry && favorites.includes(entry.full)) {
                btn.classList.add('starred');
                btn.textContent = '★';
            } else {
                btn.classList.remove('starred');
                btn.textContent = '☆';
            }
        }
        
        function updateThumbnailStrip() {
            const strip = document.getElementById('thumbnailStrip');
            strip.innerHTML = '';
            
            for (let i = 0; i < Math.min(10, allImages.length); i++) {
                const thumbIndex = (currentImageIndex + i) % allImages.length;
                const img = document.createElement('img');
                img.className = 'thumbnail' + (thumbIndex === currentImageIndex ? ' active' : '');
                img.src = getDisplaySrc(allImages[thumbIndex]);
                img.style.cursor = 'pointer';
                img.onclick = () => {
                    currentImageIndex = thumbIndex;
                    resetZoom();
                    currentRotation = 0;
                    updateImage();
                };
                
                const thumbDiv = document.createElement('div');
                thumbDiv.className = 'thumbnail' + (thumbIndex === currentImageIndex ? ' active' : '');
                thumbDiv.appendChild(img);
                strip.appendChild(thumbDiv);
            }
            
            strip.classList.add('visible');
        }
        
        function loadImageInfo() {
            const modalImg = document.getElementById('modalImage');
            modalImg.onload = function() {
                document.getElementById('infoDimensions').textContent = 
                    this.naturalWidth + ' × ' + this.naturalHeight + 'px';
            };
        }
        
        // Touch/Swipe Support
        document.addEventListener('touchstart', function(evt) {
            if (currentImageIndex === -1) return;
            touchStartX = evt.changedTouches[0].screenX;
        });
        
        document.addEventListener('touchend', function(evt) {
            if (currentImageIndex === -1) return;
            const touchEndX = evt.changedTouches[0].screenX;
            const diff = touchStartX - touchEndX;
            
            if (Math.abs(diff) > 50) {
                if (diff > 0) {
                    nextImage();
                } else {
                    previousImage();
                }
            }
        });
        
        // Tap the photo to hide/show the on-screen controls (mobile only).
        // The browser doesn't fire a click after a real swipe/drag, so this
        // doesn't conflict with the swipe navigation above.
        document.getElementById('modalImage').addEventListener('click', function() {
            toggleMobileControls();
        });
        
        // Keyboard Controls
        document.addEventListener('keydown', function(evt) {
            if (currentImageIndex === -1) return;
            
            switch(evt.key) {
                case 'Escape':
                    closeModal();
                    evt.preventDefault();
                    break;
                case 'ArrowLeft':
                    previousImage();
                    evt.preventDefault();
                    break;
                case 'ArrowRight':
                    nextImage();
                    evt.preventDefault();
                    break;
                case '+':
                case '=':
                    increaseZoom();
                    evt.preventDefault();
                    break;
                case '-':
                    decreaseZoom();
                    evt.preventDefault();
                    break;
                case '0':
                    resetZoom();
                    evt.preventDefault();
                    break;
                case 'r':
                case 'R':
                    rotateImageRight();
                    evt.preventDefault();
                    break;
                case 'q':
                case 'Q':
                    rotateImageLeft();
                    evt.preventDefault();
                    break;
                case 'w':
                case 'W':
                    toggleModalDisplayMode();
                    evt.preventDefault();
                    break;
                case 'f':
                case 'F':
                    toggleFullscreen();
                    evt.preventDefault();
                    break;
                case ' ':
                    toggleSlideshow();
                    evt.preventDefault();
                    break;
                case 'd':
                case 'D':
                    downloadImage();
                    evt.preventDefault();
                    break;
            }
        });
        
        // Mouse wheel zoom
        document.addEventListener('wheel', function(evt) {
            if (currentImageIndex === -1) return;
            
            if (evt.deltaY < 0) {
                increaseZoom();
            } else {
                decreaseZoom();
            }
            evt.preventDefault();
        }, { passive: false });
        
        // Close modal when clicking outside
        document.getElementById('imageModal').addEventListener('click', function(evt) {
            if (evt.target === this) {
                closeModal();
            }
        });
        
        // Initialize on page load
        window.addEventListener('load', function() {
            initializeImages(document.querySelector('.tab-content.active'));
            updateModeUI();
            applyDisplayModeToImages(document);
        });
    </script>
</body>
</html>
"""
    
    # Write to file
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(html_content)
    
    return output_path

# =========================
# GUI wrapper (new)
# =========================

class GalleryApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Image Gallery Generator")

        self.selected_folder = tk.StringVar(value="No folder selected")
        self.output_file = None

        main_frame = ttk.Frame(root, padding=10)
        main_frame.pack(fill="both", expand=True)

        # Folder selection
        folder_frame = ttk.Frame(main_frame)
        folder_frame.pack(fill="x", pady=(0, 10))
        ttk.Button(folder_frame, text="Select Folder", command=self.select_folder).pack(side="left")
        ttk.Label(folder_frame, textvariable=self.selected_folder).pack(side="left", padx=10)

        # Web-ready image settings
        settings_frame = ttk.LabelFrame(main_frame, text="Web-Ready Images (faster loading copies)", padding=8)
        settings_frame.pack(fill="x", pady=(0, 10))

        ttk.Label(settings_frame, text="Max dimension (px):").grid(row=0, column=0, sticky="w")
        self.max_dimension_var = tk.StringVar(value="1600")
        ttk.Entry(settings_frame, textvariable=self.max_dimension_var, width=8).grid(row=0, column=1, padx=(6, 20))

        ttk.Label(settings_frame, text="JPEG quality (1-100):").grid(row=0, column=2, sticky="w")
        self.jpeg_quality_var = tk.StringVar(value="82")
        ttk.Entry(settings_frame, textvariable=self.jpeg_quality_var, width=8).grid(row=0, column=3, padx=(6, 0))

        if not PIL_AVAILABLE:
            ttk.Label(
                settings_frame,
                text="Pillow isn't installed, so web-ready copies can't be created "
                     "(run: pip install Pillow). The gallery will still work using full-size images.",
                foreground="#b00000",
                wraplength=520,
                justify="left"
            ).grid(row=1, column=0, columnspan=4, sticky="w", pady=(6, 0))

        # Progress + status
        progress_frame = ttk.Frame(main_frame)
        progress_frame.pack(fill="x", pady=(0, 10))
        ttk.Label(progress_frame, text="Progress:").pack(anchor="w")

        self.progress_var = tk.DoubleVar(value=0)
        self.progress_bar = ttk.Progressbar(
            progress_frame,
            orient="horizontal",
            length=400,
            mode="determinate",
            maximum=100,
            variable=self.progress_var
        )
        self.progress_bar.pack(fill="x", pady=5)

        self.status_label = ttk.Label(progress_frame, text="Waiting...")
        self.status_label.pack(anchor="w")

        # Buttons
        button_frame = ttk.Frame(main_frame)
        button_frame.pack(fill="x")
        self.generate_button = ttk.Button(button_frame, text="Generate Gallery", command=self.start_generation)
        self.generate_button.pack(side="left")

        self.open_button = ttk.Button(button_frame, text="Open Output Folder",
                                      command=self.open_output_folder, state="disabled")
        self.open_button.pack(side="left", padx=(10, 0))

    def select_folder(self):
        folder = filedialog.askdirectory(title="Select a folder to create gallery from")
        if folder:
            self.selected_folder.set(folder)
            self.status_label.config(text="Folder selected. Ready to generate.")
            self.progress_var.set(0)
            self.output_file = None
            self.open_button.config(state="disabled")

    def start_generation(self):
        folder = self.selected_folder.get()
        if not folder or folder == "No folder selected":
            messagebox.showwarning("No folder", "Please select a folder first.")
            return

        base_path = Path(folder)
        if not base_path.exists():
            messagebox.showerror("Error", f"Path not found: {base_path}")
            return

        try:
            max_dimension = int(self.max_dimension_var.get())
            jpeg_quality = int(self.jpeg_quality_var.get())
            if max_dimension <= 0 or not (1 <= jpeg_quality <= 100):
                raise ValueError
        except ValueError:
            messagebox.showerror("Error", "Max dimension must be a positive number and JPEG quality must be 1-100.")
            return

        self.generate_button.config(state="disabled")
        self.status_label.config(text="Scanning folders...")
        self.progress_var.set(2)

        thread = threading.Thread(
            target=self._worker_generate,
            args=(base_path, max_dimension, jpeg_quality),
            daemon=True
        )
        thread.start()

    def _worker_generate(self, base_path: Path, max_dimension: int, jpeg_quality: int):
        try:
            # Use original scan function (no behavior change), excluding the web_ready folder itself
            folders_data = scan_folders_recursive(base_path)

            if not folders_data:
                self._update_progress(0, "No image folders found.")
                self.root.after(0, lambda: self.generate_button.config(state="normal"))
                return

            total_images = sum(len(v) for v in folders_data.values())

            def on_resize_progress(done, total):
                # Resizing spans roughly 5% - 85% of the progress bar
                pct = 5 + (done / max(1, total)) * 80
                self._update_progress(pct, f"Creating web-ready images... ({done}/{total})")

            if total_images > 0:
                self._update_progress(5, f"Creating web-ready images... (0/{total_images})")
                web_map = build_web_ready_images(
                    base_path, folders_data,
                    max_dimension=max_dimension,
                    jpeg_quality=jpeg_quality,
                    progress_callback=on_resize_progress
                )
            else:
                web_map = {}

            self._update_progress(90, "Generating HTML...")
            output_path = base_path / "image_gallery.html"
            generate_html(folders_data, output_path, web_map)
            self.output_file = output_path

            def on_done():
                self.progress_var.set(100)
                self.status_label.config(text="Done.")
                self.generate_button.config(state="normal")
                self.open_button.config(state="normal")
                messagebox.showinfo("Done", f"Gallery created:\n{output_path}")
            self.root.after(0, on_done)

        except Exception as e:
            def on_error():
                self.generate_button.config(state="normal")
                self.status_label.config(text="Error occurred.")
                messagebox.showerror("Error", str(e))
            self.root.after(0, on_error)

    def _update_progress(self, value, message):
        def gui_update():
            self.progress_var.set(value)
            self.status_label.config(text=message)
        self.root.after(0, gui_update)

    def open_output_folder(self):
        if not self.output_file:
            return
        folder = str(Path(self.output_file).parent)
        if os.name == "nt":
            os.startfile(folder)
        elif sys.platform == "darwin":
            os.system(f'open "{folder}"')
        else:
            os.system(f'xdg-open "{folder}"')

def main():
    root = tk.Tk()
    app = GalleryApp(root)
    root.mainloop()

if __name__ == "__main__":
    main()