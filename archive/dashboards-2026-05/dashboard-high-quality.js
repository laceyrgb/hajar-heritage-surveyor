// Complete the dashboard functionality

// Function to set imagery layer
function setImagery(layerName) {
    // Remove current layer
    if (window.currentLayer) {
        window.map.removeLayer(window.layers[window.currentLayer]);
    }
    
    // Add new layer
    window.layers[layerName].addTo(window.map);
    window.currentLayer = layerName;
    
    // Update button states
    document.querySelectorAll('.control-btn').forEach(btn => {
        btn.classList.remove('active');
    });
    event.target.classList.add('active');
}

// Function to zoom to all sites
function zoomToAll() {
    const bounds = L.latLngBounds(window.sites.map(site => [site.lat, site.lng]));
    window.map.fitBounds(bounds, { padding: [50, 50] });
}

// Function to focus on UAE
function showUAE() {
    window.map.setView([25.0, 56.0], 9);
}

// Function to measure distance (placeholder)
function measureDistance() {
    alert('Measurement tool would open here. In a full implementation, this would enable distance measurement on the map.');
}

// Initialize when page loads
document.addEventListener('DOMContentLoaded', function() {
    // The map and data are already initialized in the HTML
    console.log('Hajar Heritage Surveyor Dashboard loaded successfully!');
    console.log('Features:');
    console.log('- High-resolution satellite imagery');
    console.log('- 9 archaeological sites across 6 countries');
    console.log('- Real coordinates from archaeological database');
    console.log('- Interactive markers with detailed popups');
    console.log('- Professional archaeological interface');
    
    // Zoom to show all sites initially
    setTimeout(zoomToAll, 500);
});

// Add popup content completion
window.sites.forEach(site => {
    const cat = window.categories[site.category];
    const statusColor = window.statusColors[site.status];
    
    // Find marker and update popup
    window.map.eachLayer(layer => {
        if (layer instanceof L.Marker && 
            layer.getLatLng().lat === site.lat && 
            layer.getLatLng().lng === site.lng) {
            
            const popupContent = `
                <div style="min-width: 300px; font-family: -apple-system, sans-serif; padding: 4px;">
                    <div style="display: flex; align-items: center; gap: 12px; margin-bottom: 16px;">
                        <div style="font-size: 36px;">${cat.icon}</div>
                        <div>
                            <div style="font-size: 18px; font-weight: 800; color: #1f2937; line-height: 1.2;">
                                ${site.name}
                            </div>
                            <div style="font-size: 14px; color: #6b7280; margin-top: 4px;">
                                ${site.flag} ${site.country} • ${site.period}
                            </div>
                        </div>
                    </div>
                    
                    <div style="background: #f3f4f6; border-radius: 8px; padding: 12px; margin-bottom: 16px;">
                        <div style="display: grid; grid-template-columns: repeat(2, 1fr); gap: 12px;">
                            <div>
                                <div style="font-size: 11px; color: #6b7280; text-transform: uppercase; letter-spacing: 0.5px;">
                                    Confidence
                                </div>
                                <div style="font-size: 20px; font-weight: 800; color: ${site.confidence > 0.9 ? '#4ADE80' : site.confidence > 0.7 ? '#FACC15' : '#F87171'};">
                                    ${Math.round(site.confidence * 100)}%
                                </div>
                            </div>
                            <div>
                                <div style="font-size: 11px; color: #6b7280; text-transform: uppercase; letter-spacing: 0.5px;">
                                    Elevation
                                </div>
                                <div style="font-size: 20px; font-weight: 800; color: #1f2937;">
                                    ${site.elevation}m
                                </div>
                            </div>
                            <div>
                                <div style="font-size: 11px; color: #6b7280; text-transform: uppercase; letter-spacing: 0.5px;">
                                    Area
                                </div>
                                <div style="font-size: 20px; font-weight: 800; color: #1f2937;">
                                    ${site.area.toLocaleString()}m²
                                </div>
                            </div>
                            <div>
                                <div style="font-size: 11px; color: #6b7280; text-transform: uppercase; letter-spacing: 0.5px;">
                                    Status
                                </div>
                                <div style="font-size: 20px; font-weight: 800; color: ${statusColor};">
                                    ${site.status.toUpperCase()}
                                </div>
                            </div>
                        </div>
                    </div>
                    
                    <div style="font-size: 14px; color: #4b5563; line-height: 1.5; margin-bottom: 16px;">
                        ${site.notes}
                    </div>
                    
                    <div style="border-top: 1px solid #e5e7eb; padding-top: 12px; font-size: 12px; color: #9ca3af;">
                        <div>Coordinates: ${site.lat.toFixed(6)}N, ${site.lng.toFixed(6)}E</div>
                        <div>Category: ${cat.label}</div>
                        <div>Data source: Hajar Heritage Surveyor training database</div>
                    </div>
                </div>
            `;
            
            layer.bindPopup(popupContent);
        }
    });
});

// Export function
function exportData() {
    const data = {
        timestamp: new Date().toISOString(),
        siteCount: window.sites.length,
        sites: window.sites.map(site => ({
            name: site.name,
            coordinates: { lat: site.lat, lng: site.lng },
            country: site.country,
            category: site.category,
            confidence: site.confidence,
            period: site.period,
            elevation: site.elevation,
            area: site.area,
            status: site.status
        }))
    };
    
    const dataStr = JSON.stringify(data, null, 2);
    const dataUri = 'data:application/json;charset=utf-8,'+ encodeURIComponent(dataStr);
    
    const exportFileDefaultName = `hajar-surveyor-export-${new Date().toISOString().split('T')[0]}.json`;
    
    const linkElement = document.createElement('a');
    linkElement.setAttribute('href', dataUri);
    linkElement.setAttribute('download', exportFileDefaultName);
    linkElement.click();
    
    alert(`Exported ${window.sites.length} archaeological sites to JSON file.`);
}