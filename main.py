"""
Minecraft Realm Map Website
Backend server for rendering and serving interactive world map.
"""

import os
import io
import json
from pathlib import Path
from datetime import datetime
from flask import Flask, render_template, jsonify, send_file
from flask_cors import CORS
from PIL import Image
import threading
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

from world_parser import WorldParser, find_world_directory


app = Flask(__name__)
CORS(app)

# Configuration
WORLD_PATH = None
PARSER = None
LAST_UPDATE = None
UPDATE_LOCK = threading.Lock()


class WorldChangeHandler(FileSystemEventHandler):
    """Handle world file changes and trigger map regeneration."""
    
    def on_modified(self, event):
        """Called when world files are modified."""
        if event.src_path.endswith('.mca'):
            global LAST_UPDATE
            with UPDATE_LOCK:
                LAST_UPDATE = datetime.now()
            print(f"World updated: {event.src_path}")


def start_world_watcher():
    """Start monitoring world files for changes."""
    if not WORLD_PATH:
        return
    
    event_handler = WorldChangeHandler()
    observer = Observer()
    observer.schedule(event_handler, str(Path(WORLD_PATH) / "region"), recursive=False)
    observer.daemon = True
    observer.start()
    print("World watcher started")


@app.route('/')
def index():
    """Serve the map webpage."""
    return render_template('index.html')


@app.route('/api/map')
def get_map():
    """Get rendered map as PNG image."""
    if not PARSER:
        return jsonify({'error': 'World not loaded'}), 400
    
    try:
        # Generate heightmap image
        img = PARSER.generate_height_map_image(width=1024, height=1024)
        
        # Convert to PNG bytes
        img_io = io.BytesIO()
        img.save(img_io, 'PNG', quality=85)
        img_io.seek(0)
        
        return send_file(img_io, mimetype='image/png')
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/status')
def status():
    """Get server status and world info."""
    return jsonify({
        'world_loaded': PARSER is not None,
        'world_path': str(WORLD_PATH) if WORLD_PATH else None,
        'last_update': LAST_UPDATE.isoformat() if LAST_UPDATE else None,
        'timestamp': datetime.now().isoformat(),
    })


@app.route('/api/chunks')
def get_chunks():
    """Get list of available chunks."""
    if not PARSER:
        return jsonify({'error': 'World not loaded'}), 400
    
    try:
        region_files = PARSER.get_region_files()
        chunks = []
        
        for region_file in region_files:
            # Parse filename: r.X.Z.mca
            parts = region_file.stem.split('.')
            if len(parts) >= 3:
                try:
                    rx = int(parts[1])
                    rz = int(parts[2])
                    chunks.append({'rx': rx, 'rz': rz, 'file': region_file.name})
                except ValueError:
                    pass
        
        return jsonify({
            'total_chunks': len(chunks),
            'chunks': chunks,
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500


def initialize_world():
    """Load and initialize world parser."""
    global WORLD_PATH, PARSER, LAST_UPDATE
    
    # Try to auto-detect world directory
    world_dir = os.getenv('MINECRAFT_WORLD_PATH')
    
    if not world_dir:
        detected = find_world_directory()
        if detected:
            world_dir = str(detected)
        else:
            print("Could not find Minecraft world. Set MINECRAFT_WORLD_PATH environment variable.")
            return False
    
    try:
        WORLD_PATH = world_dir
        PARSER = WorldParser(world_dir)
        LAST_UPDATE = datetime.now()
        
        region_files = PARSER.get_region_files()
        print(f"✓ World loaded: {WORLD_PATH}")
        print(f"✓ Found {len(region_files)} region files")
        
        return True
    except Exception as e:
        print(f"✗ Error loading world: {e}")
        return False


if __name__ == '__main__':
    # Initialize world
    if initialize_world():
        # Start file watcher
        start_world_watcher()
        
        # Create templates directory
        Path('templates').mkdir(exist_ok=True)
        
        # Start server
        print("\n🗺️  Minecraft Realm Map Server")
        print("📍 Open http://localhost:5000 in your browser")
        print("🔄 Map will auto-update when world changes")
        print("-" * 50)
        
        app.run(debug=True, host='0.0.0.0', port=5000, use_reloader=False)
    else:
        print("Failed to initialize world. Please check your world path.")
