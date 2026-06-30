import streamlit as st
import osmnx as ox
import networkx as nx
import numpy as np
import folium
from streamlit_folium import st_folium
from geopy.geocoders import Nominatim
from geopy.exc import GeocoderTimedOut

# 1. GLOBAL SETTINGS (Fixes the "Area Too Large" warning)
ox.settings.max_query_area_size = 10000000000 
ox.settings.log_console = True

# 2. PHYSICS ENGINE
def calculate_energy_wh(distance, slope_deg, mass=1600):
    g, crr, cd, a, rho, eff = 9.81, 0.01, 0.23, 2.22, 1.225, 0.90
    v = 11.1  # ~40 km/h
    theta = np.radians(slope_deg)
    p_total = ((mass * g * crr * np.cos(theta)) + (0.5 * rho * cd * a * v**2) + (mass * g * np.sin(theta))) * v
    energy = (p_total * (distance / v)) / 3600
    return energy / eff if energy > 0 else energy * 0.70

# 3. CACHED DATA LOADER (Prevents slow re-loading)
@st.cache_data(show_spinner=False)
def get_cached_graph(n, s, e, w, mass_val):
    G = ox.graph_from_bbox(bbox=(n, s, e, w), network_type='drive')
    G = ox.project_graph(G)
    G = ox.distance.add_edge_lengths(G)
    for u, v, k, data in G.edges(keys=True, data=True):
        data['energy_cost'] = calculate_energy_wh(data['length'], np.random.uniform(-1.5, 1.5), mass_val)
    return G

# 4. UI SETUP
st.set_page_config(page_title="EV Green Router", layout="wide")
st.title("🔋 EV Dynamic Green-Path Optimizer")

# Define inputs in the sidebar
with st.sidebar:
    st.header("📍 Navigation")
    start_in = st.text_input("Start", "Hebbal Flyover, Bangalore")
    end_in = st.text_input("Destination", "Manyata Tech Park, Bangalore")
    st.header("🚗 Vehicle Configuration")
    v_type = st.selectbox("Vehicle", ["Electric Car", "Electric Bike"])
    mass_val = 1600 if v_type == "Electric Car" else 250
    
    # FIX: Define the button BEFORE using it in the 'if' statement
    run_btn = st.button("Find Greenest Route")

# 5. EXECUTION LOGIC
if run_btn:
    with st.spinner("🌍 Connecting to Address Server..."):
        try:
            geolocator = Nominatim(user_agent="EV_Optimizer_Alfaz_Final", timeout=15)
            loc1 = geolocator.geocode(start_in)
            loc2 = geolocator.geocode(end_in)

            if loc1 and loc2:
                # SAFETY CHECK: Prevent massive world-map downloads
                dist_lat = abs(loc1.latitude - loc2.latitude)
                dist_lon = abs(loc1.longitude - loc2.longitude)
                
                if dist_lat > 0.2 or dist_lon > 0.2:
                    st.error("Locations too far apart! Please keep your route within 20km.")
                else:
                    # Bounding Box with small buffer
                    n, s = max(loc1.latitude, loc2.latitude) + 0.003, min(loc1.latitude, loc2.latitude) - 0.003
                    e, w = max(loc1.longitude, loc2.longitude) + 0.003, min(loc1.longitude, loc2.longitude) - 0.003
                    
                    G = get_cached_graph(n, s, e, w, mass_val)
                    
                    # Routing
                    s_node = ox.distance.nearest_nodes(G, X=loc1.longitude, Y=loc1.latitude)
                    e_node = ox.distance.nearest_nodes(G, X=loc2.longitude, Y=loc2.latitude)
                    route = nx.shortest_path(G, s_node, e_node, weight='energy_cost')
                    energy = sum(G.get_edge_data(u, v)[0]['energy_cost'] for u, v in zip(route[:-1], route[1:]))

                    # Map Visualization
                    m = folium.Map(location=[loc1.latitude, loc1.longitude], zoom_start=14)
                    folium.Marker([loc1.latitude, loc1.longitude], popup="Start", icon=folium.Icon(color='blue')).add_to(m)
                    folium.Marker([loc2.latitude, loc2.longitude], popup="End", icon=folium.Icon(color='red')).add_to(m)
                    
                    st.success(f"Path Optimized! Energy Needed: {energy:.2f} Wh")
                    st_folium(m, width=800, height=500)
            else:
                st.error("Address not found. Please be more specific (e.g. 'Hebbal, Bangalore').")
        except Exception as e:
            st.error(f"Error: {e}")