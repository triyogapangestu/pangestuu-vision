@echo off

echo ======================================
echo KALARRA V3.8.5 YOLO PRODUCTION
echo ======================================

call C:\label-studio-project\venv311\Scripts\activate

echo Python:
where python

echo Torch:
python -c "import torch;print(torch.__version__)"

echo Starting Flask...

cd /d C:\projectgresik\kalarra_vision_with_tcp_capture_v3_8_5_trigger_yolo_production_fix

python app.py

pause