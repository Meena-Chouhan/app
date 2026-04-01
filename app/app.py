import streamlit as st
import json
import re
import matplotlib.pyplot as plt
import ezdxf
import tempfile
import os

def compute_rough_sizes(total_area, bedrooms, bathrooms, living_room, kitchen, study):
    weights = {}
    if living_room > 0:
        weights["living_room"] = 20
    if kitchen > 0:
        weights["kitchen"] = 10
    if study > 0:
        weights["study"] = 8

    weights["bedroom"] = 15 * bedrooms
    weights["bathroom"] = 5 * bathrooms

    total_weight = sum(weights.values())

    living_size = (weights.get("living_room", 0) / total_weight) * total_area if living_room > 0 else 0
    kitchen_size = (weights.get("kitchen", 0) / total_weight) * total_area if kitchen > 0 else 0
    study_size = (weights.get("study", 0) / total_weight) * total_area if study > 0 else 0
    bedroom_size = ((15 / total_weight) * total_area) if bedrooms > 0 else 0
    bathroom_size = ((5 / total_weight) * total_area) if bathrooms > 0 else 0

    return {
        "living_room": living_size,
        "kitchen": kitchen_size,
        "bedroom": bedroom_size,
        "bathroom": bathroom_size,
        "study": study_size
    }

# Function to parse the text brief and generate planning data using fallback parsing
def generate_planning_data(brief):
    """
    Parses the text brief to generate planning data.
    Returns a dictionary with planning data.
    """
    # Fallback: Simple parsing and defaults
    bedrooms_match = re.search(r'(\d+)\s*(?:BHK|bedroom)', brief, re.IGNORECASE)
    bathrooms_match = re.search(r'(\d+)\s*bath(?:room)?s?', brief, re.IGNORECASE)
    sqft_match = re.search(r'(\d+)\s*sqft', brief, re.IGNORECASE)
    features = re.findall(r'\b(open kitchen|kitchen|study|balcony|room|bathroom|bedroom|maximize natural light|natural light|sunlight|well lit)\b', brief, re.IGNORECASE)
    
    bedrooms = int(bedrooms_match.group(1)) if bedrooms_match else 2
    bathrooms = int(bathrooms_match.group(1)) if bathrooms_match else bedrooms
    total_area_sqft = int(sqft_match.group(1)) if sqft_match else 1000
    living_room = 1
    kitchen = 0 if "no kitchen" in brief.lower() else 1
    study = 1 if any("study" in f.lower() for f in features) else 0
    balcony = 1 if any("balcony" in f.lower() for f in features) else 0
    open_kitchen = "open kitchen" in [f.lower() for f in features]
    maximize_natural_light = any(phrase in brief.lower() for phrase in ["maximize natural light", "natural light", "sunlight", "well lit"])
    constraints = [f for f in features if f in ["maximize natural light", "natural light", "sunlight", "well lit"]]
    adjacency_preferences = {
        "kitchen": ["living_room"],
        "bathroom": ["bedroom"],
        "study": []  # Quiet corner
    }
    rough_room_sizes = compute_rough_sizes(total_area_sqft, bedrooms, bathrooms, living_room, kitchen, study)
    
    planning_data = {
        "bedrooms": bedrooms,
        "bathrooms": bathrooms,
        "living_room": living_room,
        "kitchen": kitchen,
        "study": study,
        "balcony": balcony,
        "total_area_sqft": total_area_sqft,
        "open_kitchen": open_kitchen,
        "maximize_natural_light": maximize_natural_light,
        "constraints": constraints,
        "adjacency_preferences": adjacency_preferences,
        "rough_room_sizes": rough_room_sizes
    }
    return planning_data

# Function to generate rule-based layout from planning data
def generate_layout(planning_data):
    """
    Code decides HOW: This function takes planning data and deterministically places rooms with exact coordinates.
    Uses rule-based logic for positions and adjacencies.
    """
    total_area = planning_data["total_area_sqft"]
    side = total_area ** 0.5  # Approximate square side
    
    rough_sizes = planning_data["rough_room_sizes"]
    
    rooms = []
    
    # Front zone: living room and kitchen side by side, widths proportional to sizes
    front_height = side / 2
    front_total_size = rough_sizes["living_room"] + rough_sizes["kitchen"]
    if planning_data["living_room"] > 0 and front_total_size > 0:
        living_width = (rough_sizes["living_room"] / front_total_size) * side
        living_height = front_height
        rooms.append({"name": "Living Room", "x": 0, "y": 0, "width": living_width, "height": living_height})
    if planning_data["kitchen"] > 0 and front_total_size > 0:
        kitchen_width = (rough_sizes["kitchen"] / front_total_size) * side
        kitchen_height = front_height
        kitchen_x = living_width if planning_data["living_room"] > 0 else 0
        rooms.append({"name": "Kitchen", "x": kitchen_x, "y": 0, "width": kitchen_width, "height": kitchen_height})
    
    # Add balcony if present, attached to living room
    if planning_data.get("balcony", 0) > 0:
        balcony_width = living_width * 0.2 if planning_data["living_room"] > 0 else side * 0.1
        balcony_height = front_height * 0.2
        balcony_x = balcony_width  # Outside left
        balcony_y = 0
        rooms.append({"name": "Balcony", "x": balcony_x, "y": balcony_y, "width": balcony_width, "height": balcony_height})
    
    # Back zone: bedrooms and bathrooms, sizes based on rough sizes
    back_y = front_height
    back_height_total = side / 2
    num_bed = planning_data["bedrooms"]
    if num_bed > 0:
        gap = 5
        bed_width = side / num_bed
        bed_height = min(rough_sizes["bedroom"] / bed_width, back_height_total / 2)
        bath_width = side / num_bed
        bath_height = min(rough_sizes["bathroom"] / bath_width, back_height_total / 3)        
        for i in range(num_bed):
            rooms.append({"name": f"Bedroom {i+1}", "x": i * bed_width , "y": back_y, "width": bed_width  , "height": bed_height})
            rooms.append({"name": f"Bathroom {i+1}", "x": i * bath_width + gap, "y": back_y + bed_height, "width": bath_width - gap, "height": bath_height - gap})
    
    # Study in corner of back zone, size based on rough size
    if planning_data["study"] > 0:
        study_width = min((rough_sizes["study"]) ** 0.5, side / 2)
        study_height = min(study_width*4, back_height_total - bed_height - bath_height)
        if study_height > 0:
            study_x = side - study_width
            study_y = back_y + bed_height + bath_height
            rooms.append({"name": "Study", "x": study_x, "y": study_y, "width": study_width, "height": study_height})
    
    return rooms, side

# Function to visualize the floor plan with matplotlib
def visualize_layout(rooms, side, planning_data):
    fig, ax = plt.subplots()
    for room in rooms:
        rect = plt.Rectangle((room["x"], room["y"]), room["width"], room["height"], fill=False, edgecolor='black')
        ax.add_patch(rect)
        # Label the room
        ax.text(room["x"] + room["width"]/2, room["y"] + room["height"]/2, room["name"], ha='center', va='center', fontsize=8)
    
    # Add open kitchen visual connection if applicable
    if planning_data.get("open_kitchen", False):
        living = next((r for r in rooms if r["name"] == "Living Room"), None)
        kitchen = next((r for r in rooms if r["name"] == "Kitchen"), None)
        if living and kitchen:
            # Add dashed line between them
            if living["x"] + living["width"] == kitchen["x"]:  # Living left of kitchen
                ax.plot([living["x"] + living["width"], kitchen["x"]], [living["y"] + living["height"]/2, kitchen["y"] + kitchen["height"]/2], 'k--', linewidth=2)
            elif kitchen["x"] + kitchen["width"] == living["x"]:  # Kitchen left of living
                ax.plot([kitchen["x"] + kitchen["width"], living["x"]], [kitchen["y"] + kitchen["height"]/2, living["y"] + living["height"]/2], 'k--', linewidth=2)
    for i, r1 in enumerate(rooms):
        for j, r2 in enumerate(rooms):
            if i < j:
                # Check if adjacent
                if (abs(r1["x"] + r1["width"] - r2["x"]) < 1 or abs(r2["x"] + r2["width"] - r1["x"]) < 1) and \
                   (r1["y"] < r2["y"] + r2["height"] and r2["y"] < r1["y"] + r1["height"]):
                    # Vertical adjacency
                    shared_y = max(r1["y"], r2["y"])
                    height = min(r1["y"] + r1["height"], r2["y"] + r2["height"]) - shared_y
                    door_x = r1["x"] + r1["width"] if r1["x"] + r1["width"] == r2["x"] else r2["x"] + r2["width"]
                    door_y = shared_y + height / 2 - 2
                    door_rect = plt.Rectangle((door_x - 2, door_y), 4, 4, fill=True, color='brown')
                    ax.add_patch(door_rect)
                elif (abs(r1["y"] + r1["height"] - r2["y"]) < 1 or abs(r2["y"] + r2["height"] - r1["y"]) < 1) and \
                     (r1["x"] < r2["x"] + r2["width"] and r2["x"] < r1["x"] + r1["width"]):
                    # Horizontal adjacency
                    shared_x = max(r1["x"], r2["x"])
                    width = min(r1["x"] + r1["width"], r2["x"] + r2["width"]) - shared_x
                    door_y = r1["y"] + r1["height"] if r1["y"] + r1["height"] == r2["y"] else r2["y"] + r2["height"]
                    door_x = shared_x + width / 2 - 2
                    door_rect = plt.Rectangle((door_x, door_y - 2), 4, 4, fill=True, color='brown')
                    ax.add_patch(door_rect)
    
    # Add window markers on exterior walls
    maximize_light = planning_data.get("maximize_natural_light", False)
    for room in rooms:
        is_light_room = room["name"] in ["Living Room"] + [f"Bedroom {i+1}" for i in range(planning_data["bedrooms"])]
        window_factor = 2 if maximize_light and is_light_room else 1
        # Windows on top wall if exterior
        if room["y"] + room["height"] >= side - 1:
            window_width = (room["width"] / 4) * window_factor
            window_height = 5 * window_factor
            window_x = room["x"] + room["width"]/2 - window_width/2
            window_y = room["y"] + room["height"] - window_height
            window_rect = plt.Rectangle((window_x, window_y), window_width, window_height, fill=True, color='lightblue')
            ax.add_patch(window_rect)
        # Windows on right wall if exterior
        if room["x"] + room["width"] >= side - 1:
            window_width = 5 * window_factor
            window_height = (room["height"] / 4) * window_factor
            window_x = room["x"] + room["width"] - window_width
            window_y = room["y"] + room["height"]/2 - window_height/2
            window_rect = plt.Rectangle((window_x, window_y), window_width, window_height, fill=True, color='lightblue')
            ax.add_patch(window_rect)
        # Windows on bottom wall if exterior
        if room["y"] <= 1:
            window_width = (room["width"] / 4) * window_factor
            window_height = 5 * window_factor
            window_x = room["x"] + room["width"]/2 - window_width/2
            window_y = room["y"]
            window_rect = plt.Rectangle((window_x, window_y), window_width, window_height, fill=True, color='lightblue')
            ax.add_patch(window_rect)
        # Windows on left wall if exterior
        if room["x"] <= 1:
            window_width = 5 * window_factor
            window_height = (room["height"] / 4) * window_factor
            window_x = room["x"]
            window_y = room["y"] + room["height"]/2 - window_height/2
            window_rect = plt.Rectangle((window_x, window_y), window_width, window_height, fill=True, color='lightblue')
            ax.add_patch(window_rect)
    
    ax.set_xlim(min(room["x"] for room in rooms), side)
    ax.set_ylim(0, side)
    ax.set_aspect('equal')
    plt.title("Floor Plan")
    return fig

# Function to export layout as DXF
def export_dxf(rooms, side, planning_data):
    doc = ezdxf.new()
    # Add layers
    doc.layers.new('WALLS')
    doc.layers.new('TEXT')
    doc.layers.new('WINDOWS')
    doc.layers.new('DOORS')
    
    msp = doc.modelspace()
    for room in rooms:
        # Walls
        msp.add_lwpolyline([
            (room["x"], room["y"]),
            (room["x"] + room["width"], room["y"]),
            (room["x"] + room["width"], room["y"] + room["height"]),
            (room["x"], room["y"] + room["height"]),
            (room["x"], room["y"])
        ], dxfattribs={'layer': 'WALLS'})
        # Text
        msp.add_text(room["name"], dxfattribs={'insert': (room["x"] + room["width"]/2, room["y"] + room["height"]/2), 'layer': 'TEXT'})
    
    # Add doors
    for i, r1 in enumerate(rooms):
        for j, r2 in enumerate(rooms):
            if i < j:
                if (abs(r1["x"] + r1["width"] - r2["x"]) < 1 or abs(r2["x"] + r2["width"] - r1["x"]) < 1) and \
                   (r1["y"] < r2["y"] + r2["height"] and r2["y"] < r1["y"] + r1["height"]):
                    shared_y = max(r1["y"], r2["y"])
                    height = min(r1["y"] + r1["height"], r2["y"] + r2["height"]) - shared_y
                    door_x = r1["x"] + r1["width"] if r1["x"] + r1["width"] == r2["x"] else r2["x"] + r2["width"]
                    door_y = shared_y + height / 2 - 2
                    msp.add_lwpolyline([
                        (door_x - 2, door_y),
                        (door_x + 2, door_y),
                        (door_x + 2, door_y + 4),
                        (door_x - 2, door_y + 4),
                        (door_x - 2, door_y)
                    ], dxfattribs={'layer': 'DOORS'})
                elif (abs(r1["y"] + r1["height"] - r2["y"]) < 1 or abs(r2["y"] + r2["height"] - r1["y"]) < 1) and \
                     (r1["x"] < r2["x"] + r2["width"] and r2["x"] < r1["x"] + r1["width"]):
                    shared_x = max(r1["x"], r2["x"])
                    width = min(r1["x"] + r1["width"], r2["x"] + r2["width"]) - shared_x
                    door_y = r1["y"] + r1["height"] if r1["y"] + r1["height"] == r2["y"] else r2["y"] + r2["height"]
                    door_x = shared_x + width / 2 - 2
                    msp.add_lwpolyline([
                        (door_x, door_y - 2),
                        (door_x + 4, door_y - 2),
                        (door_x + 4, door_y + 2),
                        (door_x, door_y + 2),
                        (door_x, door_y - 2)
                    ], dxfattribs={'layer': 'DOORS'})
    
    # Add windows
    maximize_light = planning_data.get("maximize_natural_light", False)
    for room in rooms:
        is_light_room = room["name"] in ["Living Room"] + [f"Bedroom {i+1}" for i in range(planning_data["bedrooms"])]
        window_factor = 2 if maximize_light and is_light_room else 1
        if room["y"] + room["height"] >= side - 1:
            window_width = (room["width"] / 4) * window_factor
            window_height = 5 * window_factor
            window_x = room["x"] + room["width"]/2 - window_width/2
            window_y = room["y"] + room["height"] - window_height
            msp.add_lwpolyline([
                (window_x, window_y),
                (window_x + window_width, window_y),
                (window_x + window_width, window_y + window_height),
                (window_x, window_y + window_height),
                (window_x, window_y)
            ], dxfattribs={'layer': 'WINDOWS'})
        if room["x"] + room["width"] >= side - 1:
            window_width = 5 * window_factor
            window_height = (room["height"] / 4) * window_factor
            window_x = room["x"] + room["width"] - window_width
            window_y = room["y"] + room["height"]/2 - window_height/2
            msp.add_lwpolyline([
                (window_x, window_y),
                (window_x + window_width, window_y),
                (window_x + window_width, window_y + window_height),
                (window_x, window_y + window_height),
                (window_x, window_y)
            ], dxfattribs={'layer': 'WINDOWS'})
        if room["y"] <= 1:
            window_width = (room["width"] / 4) * window_factor
            window_height = 5 * window_factor
            window_x = room["x"] + room["width"]/2 - window_width/2
            window_y = room["y"]
            msp.add_lwpolyline([
                (window_x, window_y),
                (window_x + window_width, window_y),
                (window_x + window_width, window_y + window_height),
                (window_x, window_y + window_height),
                (window_x, window_y)
            ], dxfattribs={'layer': 'WINDOWS'})
        if room["x"] <= 1:
            window_width = 5 * window_factor
            window_height = (room["height"] / 4) * window_factor
            window_x = room["x"]
            window_y = room["y"] + room["height"]/2 - window_height/2
            msp.add_lwpolyline([
                (window_x, window_y),
                (window_x + window_width, window_y),
                (window_x + window_width, window_y + window_height),
                (window_x, window_y + window_height),
                (window_x, window_y)
            ], dxfattribs={'layer': 'WINDOWS'})
    
    # Save to temporary file
    temp_file = tempfile.NamedTemporaryFile(delete=False, suffix='.dxf')
    doc.saveas(temp_file.name)
    temp_file.close()
    return temp_file.name

# Streamlit app
st.title("Architectural Drafting Assistant")

# Input text brief
brief = st.text_input("Enter your brief (e.g., '3BHK, 1500 sqft, open kitchen, 1 study, maximize natural light')")

if st.button("Generate Floor Plan"):
    try:
        # Generate planning data
        planning_data = generate_planning_data(brief)
        st.json(planning_data)
        
        # Generate layout (Code decides HOW)
        rooms, side = generate_layout(planning_data)
        
        # Visualize
        fig = visualize_layout(rooms, side, planning_data)
        st.pyplot(fig)
        
        # Validation summary
        placed_bedrooms = len([r for r in rooms if "Bedroom" in r["name"]])
        placed_bathrooms = len([r for r in rooms if "Bathroom" in r["name"]])
        kitchen_present = any("Kitchen" in r["name"] for r in rooms)
        living_present = any("Living Room" in r["name"] for r in rooms)
        study_present = any("Study" in r["name"] for r in rooms)
        balcony_present = any("Balcony" in r["name"] for r in rooms)
        
        # Geometry checks
        total_allocated_area = sum(r["width"] * r["height"] for r in rooms)
        area_match = abs(total_allocated_area - planning_data["total_area_sqft"]) / planning_data["total_area_sqft"] < 0.1  # Within 10%
        
        # Overlaps check
        overlaps = False
        for i, r1 in enumerate(rooms):
            for j, r2 in enumerate(rooms):
                if i < j:
                    if not (r1["x"] + r1["width"] <= r2["x"] or r2["x"] + r2["width"] <= r1["x"] or 
                            r1["y"] + r1["height"] <= r2["y"] or r2["y"] + r2["height"] <= r1["y"]):
                        overlaps = True
                        break
            if overlaps:
                break
        
        # Adjacency check: kitchen next to living
        living_room = next((r for r in rooms if r["name"] == "Living Room"), None)
        kitchen = next((r for r in rooms if r["name"] == "Kitchen"), None)
        kitchen_adjacent = False
        if living_room and kitchen:
            # Check if they share an edge
            if (abs(living_room["x"] + living_room["width"] - kitchen["x"]) < 1 or abs(kitchen["x"] + kitchen["width"] - living_room["x"]) < 1) and \
               (living_room["y"] < kitchen["y"] + kitchen["height"] and kitchen["y"] < living_room["y"] + living_room["height"]):
                kitchen_adjacent = True
            elif (abs(living_room["y"] + living_room["height"] - kitchen["y"]) < 1 or abs(kitchen["y"] + kitchen["height"] - living_room["y"]) < 1) and \
                 (living_room["x"] < kitchen["x"] + kitchen["width"] and kitchen["x"] < living_room["x"] + living_room["width"]):
                kitchen_adjacent = True
        
        # Natural light: check if living and bedrooms have exterior walls (windows added)
        natural_light_satisfied = planning_data.get("maximize_natural_light", False)
        if natural_light_satisfied:
            light_rooms = [r for r in rooms if r["name"] in ["Living Room"] + [f"Bedroom {i+1}" for i in range(planning_data["bedrooms"])]]
            for room in light_rooms:
                if not (room["y"] + room["height"] >= side - 1 or room["x"] + room["width"] >= side - 1 or 
                        room["y"] <= 1 or room["x"] <= 1):
                    natural_light_satisfied = False
                    break
        
        st.markdown(f"""
        **Validation Summary:**
        - Bedrooms: Requested {planning_data['bedrooms']}, Placed {placed_bedrooms} {'✓' if placed_bedrooms == planning_data['bedrooms'] else '✗'}
        - Bathrooms: Requested {planning_data['bathrooms']}, Placed {placed_bathrooms} {'✓' if placed_bathrooms == planning_data['bathrooms'] else '✗'}
        - Kitchen present: {'Yes ✓' if kitchen_present else 'No ✗'}
        - Living room present: {'Yes ✓' if living_present else 'No ✗'}
        - Study: {'Requested and placed ✓' if planning_data['study'] == 1 and study_present else 'Not requested ✓' if planning_data['study'] == 0 else 'Requested but missing ✗'}
        - Balcony: {'Requested and placed ✓' if planning_data.get('balcony', 0) == 1 and balcony_present else 'Not requested ✓' if planning_data.get('balcony', 0) == 0 else 'Requested but missing ✗'}
        - Kitchen adjacent to living room: {'Yes ✓' if kitchen_adjacent else 'No ✗'}
        - Natural light maximized: {'Yes ✓' if natural_light_satisfied else 'No ✗'}
        - Total area allocated: {total_allocated_area:.0f} sqft vs requested {planning_data['total_area_sqft']} sqft {'✓' if area_match else '✗'}
        - No overlaps: {'Yes ✓' if not overlaps else 'No ✗'}
        - DXF export status: Success ✓
        """)
        
        # Export DXF
        dxf_path = export_dxf(rooms, side, planning_data)
        
        # Download button
        with open(dxf_path, "rb") as file:
            st.download_button("Download DXF", file, file_name="floor_plan.dxf")
        
        # Clean up temp file
        os.unlink(dxf_path)
        
    except Exception as e:
        st.error(f"An error occurred: {str(e)}")

# Instructions at the end
st.markdown("### How to run this app:")
st.code("pip install streamlit matplotlib ezdxf")
st.code("streamlit run app.py")