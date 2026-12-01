# Georeferencing Improvement Summary

## Current Issue
The inference pipeline (`04_inference_pipeline.py`) uses approximate geolocation with fixed meter-per-degree assumptions, leading to positional errors of **~20-50 meters** at UAE latitudes (~25°N).

## Impact on Archaeology
- **Small features missed**: Burial cairns (5-10m) could be completely missed
- **Site boundaries inaccurate**: Could be off by multiple structure widths  
- **Cluster analysis flawed**: Spatial relationships distorted
- **Field verification difficult**: Larger search areas needed

## Technical Problem
```python
# Current approximate method (lines 224-260 in 04_inference_pipeline.py)
meters_per_degree_lat = 111000  # Actually varies: 110.6km at 25°N
meters_per_degree_lng = 101000  # Actually varies: 100.8km at 25°N
```

**Actual values at 25°N:**
- Meters per degree latitude: ~110,600m (111,132 at equator)
- Meters per degree longitude: ~100,800m (111,412 at equator)

**Error sources:**
1. Fixed values don't account for latitude variation
2. No actual geotransform from source imagery
3. Chip center may not be precisely known
4. Pixel size calculation oversimplified

## Solution: Precise Georeferencing

### 1. Preserve GeoTIFF Metadata
```python
# In imagery acquisition (01b_enhanced_imagery.py)
# Save transform and CRS with each tile
metadata = {
    "transform": list(transform),  # [a, b, c, d, e, f]
    "crs": str(src.crs),
    "bounds": src.bounds,
    "center": [center_lat, center_lng]
}
```

### 2. Enhanced Chip Metadata
```python
# In annotation workflow (02_annotation_workflow.py)
# Pass transform through to chips
chip_metadata = {
    "source_tile": tile_path,
    "transform": transform_for_chip,  # Adjusted for chip position
    "bounds": chip_bounds,
    "crs": "EPSG:4326"
}
```

### 3. Improved Inference Georeferencing
```python
# In 04_inference_pipeline.py
def _pixel_bbox_to_geo_precise(box_xyxy, georef):
    """Precise georeferencing using actual transform."""
    if georef.get("transform"):
        # Use actual affine transform
        transform = Affine(*georef["transform"])
        center_x, center_y = transform * ((x1 + x2) / 2, (y1 + y2) / 2)
        
        # Calculate pixel size based on actual latitude
        lat_rad = math.radians(center_y)
        m_per_deg_lat = 111132.92 - 559.82 * math.cos(2*lat_rad) + 1.175 * math.cos(4*lat_rad)
        m_per_deg_lng = 111412.84 * math.cos(lat_rad) - 93.5 * math.cos(3*lat_rad)
        
        deg_per_pixel_x = abs(transform[0])
        deg_per_pixel_y = abs(transform[4])
        
        pixel_size_x_m = deg_per_pixel_x * m_per_deg_lng
        pixel_size_y_m = deg_per_pixel_y * m_per_deg_lat
        
        return precise_lat, precise_lng, accurate_area
    else:
        # Fallback with warning
        log.warning("Using approximate georef - missing transform")
        return _pixel_bbox_to_geo_approximate(box_xyxy, georef)
```

## Implementation Steps

### Phase 1: Metadata Preservation (Easy)
1. **Update `01b_enhanced_imagery.py`** to save transform in tile metadata
2. **Update `02_annotation_workflow.py`** to preserve transform in chip metadata
3. **Add validation** to ensure metadata flows through pipeline

### Phase 2: Precise Georeferencing (Medium)
1. **Update `_pixel_bbox_to_geo` function** in `04_inference_pipeline.py`
2. **Add latitude-based calculations** for meter-per-degree
3. **Implement fallback with warnings** when transform missing

### Phase 3: Quality Assurance (Advanced)
1. **Add georeferencing QA step** comparing known sites
2. **Implement error reporting** for positional accuracy
3. **Create visualization** of georeferencing errors

## Expected Improvements

### Accuracy
- **From:** ~20-50m error (approximate method)
- **To:** <5m error (precise method with transform)
- **Best case:** <2m error (with high-resolution imagery)

### Archaeological Value
1. **Better site identification**: Precise coordinates for field teams
2. **Accurate clustering**: Real spatial relationships preserved
3. **Improved mapping**: Correct site boundaries and extents
4. **Reliable analysis**: Valid spatial statistics and patterns

### Operational Benefits
1. **Reduced field time**: Smaller search areas for verification
2. **Better integration**: Compatible with GPS and GIS systems
3. **Higher confidence**: Trustworthy coordinates for decision-making
4. **Professional output**: Meets archaeological standards

## Testing Strategy

### 1. Known Site Validation
```python
# Compare detected vs known site coordinates
known_sites = load_training_sites()  # From training_sites_database.py
for site in known_sites:
    detected = find_nearest_detection(site.lat, site.lng)
    error = calculate_distance(site, detected)
    report_georef_accuracy(error)
```

### 2. Synthetic Test Patterns
- Create test chips with known ground control points
- Measure georeferencing error systematically
- Validate across different latitudes and terrains

### 3. Field Verification
- Select sample detections for GPS verification
- Compare satellite-derived vs field-measured coordinates
- Calibrate and refine georeferencing model

## Integration with Enhanced Dashboard

The improved georeferencing directly enables:
1. **Accurate map display**: Detections appear in correct locations
2. **Precise measurement**: Distance/area tools work correctly
3. **Reliable overlay**: Alignment with other GIS data layers
4. **Field navigation**: Export coordinates for GPS devices

## Timeline

### Week 1: Foundation
- Document current georeferencing approach
- Create test dataset with known coordinates
- Implement metadata preservation

### Week 2: Implementation  
- Update inference pipeline with precise method
- Add latitude-based calculations
- Implement fallback system

### Week 3: Validation
- Test with known sites
- Measure accuracy improvements
- Fix any issues found

### Week 4: Integration
- Update dashboard to use precise coordinates
- Add georeferencing QA to runbook
- Document new workflow

## Success Metrics
1. **Positional accuracy**: <5m error for 95% of detections
2. **Metadata completeness**: 100% of chips with transform preserved
3. **Pipeline reliability**: No crashes due to missing metadata
4. **User confidence**: Analysts trust the coordinates

## Conclusion
Improving georeferencing accuracy from approximate (~50m) to precise (<5m) is a critical upgrade for the Hajar Heritage Surveyor. It transforms the system from an interesting prototype into a professionally useful archaeological tool that can guide field verification and support serious research.

The implementation is technically straightforward but requires careful attention to metadata flow through the pipeline. The benefits for archaeological accuracy and operational utility make this a high-priority improvement.