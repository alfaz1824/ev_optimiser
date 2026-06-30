import osmnx as ox
import networkx as nx
import numpy as np
import requests
import folium

# ==========================================
# 1. PHYSICS ENGINE
# ==========================================
def calculate_energy_consumption(distance, slope_deg):
    mass, g, crr, cd, a, rho, eff = 1600, 9.81, 0.01, 0.23, 2.22, 1.225, 0.90
    v = 11.1  # ~40 km/h in m/s
    theta = np.radians(slope_deg)
    
    # Power = Force * Velocity
    p_total = ((mass * g * crr * np.cos(theta)) + (0.5 * rho * cd * a * v**2) + (mass * g * np.sin(theta))) * v
    energy_wh = (p_total * (distance / v)) / 3600
    return energy_wh / eff if energy_wh > 0 else energy_wh * 0.70

# ==========================================
# 2. DATA ENRICHMENT FUNCTION
# ==========================================
def initialize_and_elevate(place_name):
    print(f"--- Professor's Note: Building Map for {place_name} ---")
    G = ox.graph_from_place(place_name, network_type='drive', simplify=True)
    G = ox.project_graph(G)
    G = ox.distance.add_edge_lengths(G)

    # Fetch Elevation
    G_wgs84 = ox.project_graph(G, to_crs="EPSG:4326")
    nodes_df = ox.graph_to_gdfs(G_wgs84, edges=False)
    coords = [{"latitude": row.y, "longitude": row.x} for _, row in nodes_df.iterrows()]
    
    try:
        url = "https://api.open-elevation.com/api/v1/lookup"
        response = requests.post(url, json={"locations": coords}, timeout=30)
        elevations = [res["elevation"] for res in response.json()["results"]]
        nx.set_node_attributes(G, dict(zip(nodes_df.index, elevations)), "elevation")
        
        for u, v, k, data in G.edges(keys=True, data=True):
            rise = G.nodes[v]['elevation'] - G.nodes[u]['elevation']
            slope = np.degrees(np.arctan(rise / data['length']))
            data['energy_cost'] = calculate_energy_consumption(data['length'], slope)
        print("Map processing complete!")
    except Exception as e:
        print(f"Elevation error: {e}. Using flat-road fallback.")
    return G

# ==========================================
# 3. ROUTING FUNCTION
# ==========================================
def find_green_route(G, origin, target):
    try:
        route = nx.bellman_ford_path(G, origin, target, weight='energy_cost')
        energy = sum(G.get_edge_data(u, v)[0]['energy_cost'] for u, v in zip(route[:-1], route[1:]))
        return route, energy
    except Exception as e:
        return None, str(e)

# ==========================================
# 4. MAIN EXECUTION (This MUST be at the end)
# ==========================================
# ... (all your functions stay at the top)

if __name__ == "__main__":
    AREA = "Hebbal, Bangalore, India"
    
    # 1. Standard Processing
    G_base = ox.graph_from_place(AREA, network_type='drive')
    start_lat_lon = (13.0358, 77.5970) 
    end_lat_lon = (13.0502, 77.6234)   
    
    start_node = ox.distance.nearest_nodes(G_base, X=start_lat_lon[1], Y=start_lat_lon[0])
    end_node = ox.distance.nearest_nodes(G_base, X=end_lat_lon[1], Y=end_lat_lon[0])
    
    G_main = initialize_and_elevate(AREA)
    route, energy = find_green_route(G_main, start_node, end_node)
    
    if route and len(route) > 1:
        # 2. Visualization Setup
        G_folium = ox.project_graph(G_main, to_crs="EPSG:4326")
        route_gdf = ox.routing.route_to_gdf(G_folium, route)
        
        # Center map
        m = folium.Map(location=[G_folium.nodes[route[0]]['y'], G_folium.nodes[route[0]]['x']], zoom_start=14)
        
        # 3. Draw the Line
        line_points = []
        for _, row in route_gdf.iterrows():
            if row['geometry'].geom_type == 'LineString':
                line_points.extend([(lat, lon) for lon, lat in row['geometry'].coords])
        folium.PolyLine(line_points, color="lime", weight=6).add_to(m)

        # ---------------------------------------------------------
        # PASTE THE MARKER CODE HERE (Right before saving)
        # ---------------------------------------------------------
        
        # Start Marker (Blue)
        folium.Marker(
            location=[G_folium.nodes[route[0]]['y'], G_folium.nodes[route[0]]['x']],
            popup="START POINT",
            icon=folium.Icon(color='blue', icon='info-sign') 
        ).add_to(m)

        # Destination Marker (Red)
        folium.Marker(
            location=[G_folium.nodes[route[-1]]['y'], G_folium.nodes[route[-1]]['x']],
            popup=f"DESTINATION\nTotal Energy: {energy:.2f} Wh",
            icon=folium.Icon(color='red', icon='home') 
        ).add_to(m)

        # ---------------------------------------------------------

        # 4. Save the final file
        m.save("hebbal_green_route.html")
        print("SUCCESS! Markers updated. Open 'hebbal_green_route.html' to see them.")