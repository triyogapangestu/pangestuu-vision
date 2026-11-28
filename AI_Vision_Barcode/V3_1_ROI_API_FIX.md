# V3.1 ROI API Fix

Fixed:
- ROI API always returns JSON.
- Added safe JSON parsing.
- Added default ROI storage.
- Added error handling for missing roi configuration.

Endpoints:
GET /api/roi
POST /api/roi
DELETE /api/roi

The frontend should check response content before JSON parsing to avoid:
Unexpected token '<', "<!doctype" is not valid JSON
