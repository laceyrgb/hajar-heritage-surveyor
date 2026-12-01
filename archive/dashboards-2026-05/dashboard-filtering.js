// Complete filtering dashboard functionality

// Global variables
let allMarkers = [];
let visibleMarkers = [];
let activeCategories = new Set(Object.keys(categories));
let activeCountries = new Set(Object.keys(countryFlags));

// Initialize the dashboard
function initDashboard() {
    // Create filter buttons for categories
    const categoryFilters = document.getElementById('category-filters');
    Object.entries(categories).forEach(([id, cat]) => {
        const button = document.createElement('button');
        button.className = 'filter-btn active';
        button.innerHTML = `${cat.icon} ${cat.name}`;
        button.dataset.category = id;
        button.onclick = () => toggleCategoryFilter(id);
        categoryFilters.appendChild(button);
    });
    
    // Create filter buttons for countries
    const countryFilters = document.getElementById('country-filters');
    Object.entries(countryFlags).forEach(([country, flag]) => {
        const button = document.createElement('button');
        button.className = 'filter-btn active';
        button.innerHTML = `${flag} ${country}`;
        button.dataset.country = country;
        button.onclick = () => toggleCountryFilter(country);
        countryFilters.appendChild(button);
    });
    
    // Create legend items
    const legendItems = document.getElementById('legend-items');
    Object.entries(categories).forEach(([id, cat]) => {
        const item = document.createElement('div');
        item.className = 'legend-item';
        item.innerHTML = `
            <div class="legend-color" style="background: ${cat.color};"></div>
            <div class="legend-text">${cat.icon} ${cat.name}</div>
        `;
        legendItems.appendChild(item);
    });
    
    // Add all sites to map
    addSitesToMap();
    
    // Update counters
    updateCounters();
}

// Add sites to map with markers
function addSitesToMap() {
    archaeologicalSites.forEach(site => {
        const cat = categories[site.category];
        const flag = countryFlags[site.country] || '📍';
        
        // Create custom marker
        const marker = L.marker([site.lat, site.lng], {
            icon: L.divIcon({
                html: `
                    <div style="
                        width: 36px; height: 36px; background: ${cat.color};
                        border: 2px solid white; border-radius: 50%;
                        display: flex; align-items: center; justify-content: center;
                        color: white; font-size: 16px; font-weight: bold;
                        box-shadow: 0 2px 8px rgba(0,0,0,0.3);
                        cursor: pointer;
                    ">
                        ${cat.icon}
                        <div style="
                            position: absolute; bottom: -6px; right: -6px;
                            background: white; color: #1f2937;
                            width: 18px; height: 18px; border-radius: 50%;
                            display: flex; align-items: center; justify-content: center;
                            font-size: 10px; border: 1px solid ${cat.color};
                        ">
                            ${flag}
                        </div>
                    </div>
                `,
                className: '',
                iconSize: [36, 36],
                iconAnchor: [18, 18]
            })
        });
        
        // Create popup content
        const popupContent = `
            <div style="min-width: 250px; font-family: -apple-system, sans-serif;">
                <div style="display: flex; align-items: center; gap: 10px; margin-bottom: 12px;">
                    <div style="font-size: 28px;">${cat.icon}</div>
                    <div>
                        <div style="font-size: 16px; font-weight: 800; color: #1f2937;">
                            ${site.name}
                        </div>
                        <div style="font-size: 12px; color: #6b7280;">
                            ${flag} ${site.country} • ${cat.name}
                        </div>
                    </div>
                </div>
                <div style="background: #f3f4f6; border-radius: 6px; padding: 10px; margin-bottom: 12px;">
                    <div style="font-size: 11px; color: #6b7280; text-transform: uppercase; letter-spacing: 0.5px;">
                        Coordinates
                    </div>
                    <div style="font-size: 13px; font-family: monospace; color: #1f2937; margin-top: 4px;">
                        ${site.lat.toFixed(6)}N, ${site.lng.toFixed(6)}E
                    </div>
                </div>
                <div style="font-size: 12px; color: #4b5563;">
                    <div style="margin-bottom: 4px;">
                        <strong>Accuracy:</strong> ${site.accuracy}
                    </div>
                    <div>
                        <strong>ID:</strong> ${site.id}
                    </div>
                </div>
            </div>
        `;
        
        marker.bindPopup(popupContent);
        marker.addTo(map);
        marker.siteData = site;
        
        allMarkers.push(marker);
        visibleMarkers.push(marker);
    });
}

// Toggle category filter
function toggleCategoryFilter(categoryId) {
    const button = document.querySelector(`[data-category="${categoryId}"]`);
    
    if (activeCategories.has(categoryId)) {
        activeCategories.delete(categoryId);
        button.classList.remove('active');
    } else {
        activeCategories.add(categoryId);
        button.classList.add('active');
    }
    
    updateVisibleMarkers();
}

// Toggle country filter
function toggleCountryFilter(country) {
    const button = document.querySelector(`[data-country="${country}"]`);
    
    if (activeCountries.has(country)) {
        activeCountries.delete(country);
        button.classList.remove('active');
    } else {
        activeCountries.add(country);
        button.classList.add('active');
    }
    
    updateVisibleMarkers();
}

// Update visible markers based on filters
function updateVisibleMarkers() {
    // Clear current visible markers
    visibleMarkers.forEach(marker => {
        map.removeLayer(marker);
    });
    visibleMarkers = [];
    
    // Add markers that match filters
    allMarkers.forEach(marker => {
        const site = marker.siteData;
        
        const categoryMatch = activeCategories.has(site.category);
        const countryMatch = activeCountries.has(site.country);
        
        if (categoryMatch && countryMatch) {
            marker.addTo(map);
            visibleMarkers.push(marker);
        }
    });
    
    // Update counters and status
    updateCounters();
    
    // Update filter status text
    const filterStatus = document.getElementById('filter-status');
    const activeCatCount = activeCategories.size;
    const activeCountryCount = activeCountries.size;
    
    if (activeCatCount === Object.keys(categories).length && 
        activeCountryCount === Object.keys(countryFlags).length) {
        filterStatus.textContent = 'All Sites';
    } else {
        filterStatus.textContent = `${activeCatCount} types × ${activeCountryCount} countries`;
    }
}

// Update counters
function updateCounters() {
    const totalSites = allMarkers.length;
    const visibleSites = visibleMarkers.length;
    
    document.getElementById('total-sites').textContent = totalSites;
    document.getElementById('visible-sites').textContent = visibleSites;
    document.getElementById('visible-count').textContent = visibleSites;
    document.getElementById('total-count').textContent = totalSites;
}

// Control functions
function zoomToAll() {
    if (visibleMarkers.length > 0) {
        const bounds = L.latLngBounds(visibleMarkers.map(marker => marker.getLatLng()));
        map.fitBounds(bounds, { padding: [50, 50] });
    }
}

function showUAE() {
    map.setView([25.0, 56.0], 8);
    // Filter to only UAE sites
    activeCountries.clear();
    activeCountries.add('UAE');
    
    // Update filter buttons
    document.querySelectorAll('[data-country]').forEach(btn => {
        if (btn.dataset.country === 'UAE') {
            btn.classList.add('active');
        } else {
            btn.classList.remove('active');
        }
    });
    
    updateVisibleMarkers();
}

function showOman() {
    map.setView([23.0, 57.0], 8);
    // Filter to only Oman sites
    activeCountries.clear();
    activeCountries.add('Oman');
    
    // Update filter buttons
    document.querySelectorAll('[data-country]').forEach(btn => {
        if (btn.dataset.country === 'Oman') {
            btn.classList.add('active');
        } else {
            btn.classList.remove('active');
        }
    });
    
    updateVisibleMarkers();
}

function toggleSatellite() {
    if (satelliteVisible) {
        map.removeLayer(satelliteLayer);
        satelliteVisible = false;
    } else {
        map.addLayer(satelliteLayer);
        satelliteVisible = true;
    }
}

function selectAll() {
    // Select all categories
    activeCategories = new Set(Object.keys(categories));
    document.querySelectorAll('[data-category]').forEach(btn => {
        btn.classList.add('active');
    });
    
    // Select all countries
    activeCountries = new Set(Object.keys(countryFlags));
    document.querySelectorAll('[data-country]').forEach(btn => {
        btn.classList.add('active');
    });
    
    updateVisibleMarkers();
}

function exportData() {
    const data = {
        timestamp: new Date().toISOString(),
        filter: {
            categories: Array.from(activeCategories),
            countries: Array.from(activeCountries)
        },
        sites: visibleMarkers.map(marker => ({
            id: marker.siteData.id,
            name: marker.siteData.name,
            coordinates: {
                lat: marker.siteData.lat,
                lng: marker.siteData.lng
            },
            category: marker.siteData.category,
            country: marker.siteData.country,
            accuracy: marker.siteData.accuracy
        }))
    };
    
    const dataStr = JSON.stringify(data, null, 2);
    const dataUri = 'data:application/json;charset=utf-8,' + encodeURIComponent(dataStr);
    
    const linkElement = document.createElement('a');
    linkElement.setAttribute('href', dataUri);
    linkElement.setAttribute('download', `hajar-filtered-sites-${new Date().toISOString().split('T')[0]}.json`);
    linkElement.click();
    
    alert(`Exported ${visibleMarkers.length} filtered archaeological sites to JSON file.`);
}

// Initialize when page loads
document.addEventListener('DOMContentLoaded', function() {
    initDashboard();
    
    // Zoom to show all sites initially
    setTimeout(zoomToAll, 500);
    
    console.log('✅ Hajar Heritage Surveyor Filter Dashboard loaded successfully!');
    console.log(`📊 ${allMarkers.length} archaeological sites loaded`);
    console.log('🎯 Filtering by category and country enabled');
    console.log('🗺️ Interactive map with satellite toggle available');
});