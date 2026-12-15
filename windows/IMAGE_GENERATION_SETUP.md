# Offline image generation setup for own.ai

own.ai uses FastSD CPU as a separate local image engine. It runs on your PC; own.ai sends requests only to `http://127.0.0.1:8000`. No hosted image API is used.

## Hardware profile

For an 8 GB RAM Intel CPU laptop, start with FastSD's **LCM mode / SD-Turbo**, CPU backend, 512x512, one image and one inference step. FastSD's README lists 2 GB minimum RAM for LCM mode. LCM-LoRA is listed at 4 GB minimum. Actual speed depends on CPU and available memory; expect image generation to take time.

## One-time setup (internet required)

1. Download FastSD CPU from https://github.com/rupeshs/fastsdcpu/releases or clone https://github.com/rupeshs/fastsdcpu.
2. Extract it to `windows/fastsdcpu` inside this own.ai project.
3. Install Python and `uv` as required by FastSD CPU.
4. Double-click `windows/fastsdcpu/install.bat` and wait for installation to finish.
5. Start FastSD's Web UI using `windows/fastsdcpu/start-webui.bat`.
6. In FastSD, use the default LCM / SD-Turbo model and generate one test image while connected to the internet. This downloads/caches the model files needed for offline use.
7. Close the Web UI, then start the API server using `windows/fastsdcpu/start-webserver.bat`.

The API server should be available at http://127.0.0.1:8000/api/docs.

## Daily use

1. Start the FastSD API server with `start-webserver.bat`.
2. Start own.ai with `start-ownai.bat`.
3. Open Image generation in own.ai, enter a prompt and click Generate image.
4. Generated images are saved under `windows/data/generated_images`.

After the model has been downloaded and cached, generation can run without internet. Keep the FastSD API server open while generating images.

## Notes

- The image engine is separate from the own.ai text model and uses its own model files.
- own.ai requests 512x512, one image, CPU LCM mode, and local/offline model use.
- If FastSD reports that a model is missing, open FastSD Web UI while online and generate a test image to cache the model first.
- This is a local integration. No image generation is run on GitHub or in the cloud.
