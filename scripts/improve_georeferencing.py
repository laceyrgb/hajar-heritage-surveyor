#!/usr/bin/env python3
"""
Demonstration of improved georeferencing for Hajar Heritage Surveyor.
Shows the difference between approximate and precise geolocation methods.
"""

import math
import json
from pathlib import Path

def approximate_georef(bbox_pixels, chip_center_lat, chip_center_lng, chip_size=512, resolution=10):
    """
    Original approximate method from inference pipeline.
    Uses fixed meter-per-degree assumptions.
    """
    x1, y1, x2, y2 = bbox_pixels
    
    # Fixed assumptions (problematic!)
    meters_per_degree_lat = 111000  # Actually varies with latitude
    meters_per_degree_lng = 101000  # Actually varies with latitude
    
    chip_extent_lat = (chip_size * resolution) / meters_per_degree_lat
    chip_extent_lng = (chip_size * resolution) / meters_per_degree_lng
    
    det_cx = (x1 + x2) / 2 / chip_size
    det_cy = (y1 + y2) / 2 / chip_size
    
    det_lat = chip_center_lat + (0.5 - det_cy) * chip_extent_lat
    det_lng = chip_center_lng + (det_cx - 0.5) * chip_extent_lng
    
    width_m = (x2 - x1) * resolution
    height_m = (y2 - y1) * resolution
    
    return det_lat, det_lng, width_m * height_m

def precise_georef(bbox_pixels, transform, chip_center_lat):
    """
    Improved precise method using actual geotransform.
    Requires rasterio/affine transform from GeoTIFF metadata.
    """
    x1, y1, x2, y2 = bbox_pixels
    
    # Use actual transform (affine matrix)
    # transform: [a, b, c, d, e, f] where:
    # x' = a*x + b*y + c
    # y' = d*x + e*y + f
    
    center_x, center_y = transform * ((x1 + x2) / 2, (y1 + y2) / 2)
    det_lng = float(center_x)
    det_lat = float(center_y)
    
    # Calculate pixel size in meters (varies with latitude)
    # For UTM/WGS84, approximate calculations
    lat_rad = math.radians(chip_center_lat)
    meters_per_degree_lat = 111132.92 - 559.82 * math.cos(2 * lat_rad) + 1.175 * math.cos(4 * lat_rad)
    meters_per_degree_lng = 111412.84 * math.cos(lat_rad) - 93.5 * math.cos(3 * lat_rad)
    
    # Get transform resolution (degrees per pixel)
    # Assuming transform[0] = degrees per pixel in x, transform[4] = degrees per pixel in y
    deg_per_pixel_x = abs(transform[0])
    deg_per_pixel_y = abs(transform[4])
    
    pixel_size_x_m = deg_per_pixel_x * meters_per_degree_lng
    pixel_size_y_m = deg_per_pixel_y * meters_per_degree_lat
    
    width_m = (x2 - x1) * pixel_size_x_m
    height_m = (y2 - y1) * pixel_size_y_m
    
    return det_lat, det_lng, width_m * height_m

def calculate_error(approx_lat, approx_lng, precise_lat, precise_lng, chip_center_lat):
    """
    Calculate error in meters between approximate and precise methods.
    """
    lat_rad = math.radians(chip_center_lat)
    meters_per_degree_lat = 111132.92 - 559.82 * math.cos(2 * lat_rad) + 1.175 * math.cos(4 * lat_rad)
    meters_per_degree_lng = 111412.84 * math.cos(lat_rad) - 93.5 * math.cos(3 * lat_rad)
    
    lat_error_m = abs(approx_lat - precise_lat) * meters_per_degree_lat
    lng_error_m = abs(approx_lng - precise_lng) * meters_per_degree_lng
    
    total_error_m = math.sqrt(lat_error_m**2 + lng_error_m**2)
    
    return lat_error_m, lng_error_m, total_error_m

def main():
    print("🔍 Hajar Heritage Surveyor - Georeferencing Improvement Demo")
    print("=" * 60)
    
    # Example detection bbox (pixels)
    bbox = [118, 95, 236, 244]  # x1, y1, x2, y2
    chip_center_lat = 25.1
    chip_center_lng = 56.1
    chip_size = 512
    resolution = 10  # Sentinel-2 resolution
    
    print(f"\n📐 Detection Parameters:")
    print(f"  Bounding box: {bbox} pixels")
    print(f"  Chip center: {chip_center_lat:.6f}N, {chip_center_lng:.6f}E")
    print(f"  Chip size: {chip_size}px")
    print(f"  Resolution: {resolution}m/px")
    
    # 1. Approximate method (current)
    print(f"\n📍 1. APPROXIMATE METHOD (Current):")
    approx_lat, approx_lng, approx_area = approximate_georef(
        bbox, chip_center_lat, chip_center_lng, chip_size, resolution
    )
    print(f"  Location: {approx_lat:.6f}N, {approx_lng:.6f}E")
    print(f"  Area: {approx_area:.0f} m²")
    
    # 2. Precise method (improved)
    print(f"\n🎯 2. PRECISE METHOD (Improved):")
    
    # Create a sample transform (simulating GeoTIFF metadata)
    # For UAE at ~25°N, degrees per pixel ~0.000089 (10m at equator)
    deg_per_pixel = 0.000089  # Approximate for 25°N latitude
    transform = [deg_per_pixel, 0, chip_center_lng - (chip_size/2) * deg_per_pixel,
                 0, -deg_per_pixel, chip_center_lat + (chip_size/2) * deg_per_pixel]
    
    precise_lat, precise_lng, precise_area = precise_georef(
        bbox, transform, chip_center_lat
    )
    print(f"  Location: {precise_lat:.6f}N, {precise_lng:.6f}E")
    print(f"  Area: {precise_area:.0f} m²")
    
    # 3. Error analysis
    print(f"\n📊 3. ERROR ANALYSIS:")
    lat_error, lng_error, total_error = calculate_error(
        approx_lat, approx_lng, precise_lat, precise_lng, chip_center_lat
    )
    print(f"  Latitude error: {lat_error:.1f} m")
    print(f"  Longitude error: {lng_error:.1f} m")
    print(f"  Total error: {total_error:.1f} m")
    
    # 4. Impact on archaeology
    print(f"\n🏛️ 4. ARCHAEOLOGICAL IMPACT:")
    print(f"  At {total_error:.1f}m error:")
    print(f"  - Could miss small features (burial cairns ~5-10m)")
    print(f"  - Site boundaries could be off by multiple structure widths")
    print(f"  - Cluster analysis would be inaccurate")
    print(f"  - Field verification would need larger search area")
    
    # 5. Recommendations
    print(f"\n💡 5. RECOMMENDATIONS FOR IMPROVEMENT:")
    print(f"  A. Preserve GeoTIFF transform metadata through pipeline")
    print(f"  B. Use rasterio for precise georeferencing")
    print(f"  C. Calculate pixel size based on actual latitude")
    print(f"  D. Store CRS information with each chip")
    print(f"  E. Add georeferencing QA step to pipeline")
    
    # 6. Implementation example
    print(f"\n🔧 6. IMPLEMENTATION EXAMPLE:")
    print(f"  In 04_inference_pipeline.py, replace:")
    print(f"    if transform is None:  # approximate fallback")
    print(f"  with:")
    print(f"    if transform is None:")
    print(f"        log.warning('Using approximate georef - add transform to metadata')")
    print(f"        # ... approximate method with warnings")
    print(f"    else:")
    print(f"        # ... precise method using actual transform")
    
    print(f"\n✅ Summary: Improving georeferencing accuracy from ~{total_error:.0f}m")
    print(f"   to <5m is critical for archaeological applications.")
    
    # Save sample data for testing
    sample_data = {
        "detection_id": "DET-0001",
        "bbox_pixels": bbox,
        "chip_center": [chip_center_lat, chip_center_lng],
        "approximate_location": [approx_lat, approx_lng],
        "precise_location": [precise_lat, precise_lng],
        "error_meters": total_error,
        "recommendations": [
            "Preserve GeoTIFF transform in chip metadata",
            "Use rasterio for coordinate transformation",
            "Add latitude-based meter-per-degree calculation",
            "Implement georeferencing QA step"
        ]
    }
    
    output_path = Path(__file__).parent.parent / "georef_improvement_demo.json"
    with open(output_path, 'w') as f:
        json.dump(sample_data, f, indent=2)
    
    print(f"\n📁 Sample data saved to: {output_path}")

if __name__ == "__main__":
    main()