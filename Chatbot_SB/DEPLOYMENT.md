# Deploy SquareBits Assistant

This project is a FastAPI app serving `index.html` and the `/chat` API from the same service.

## Render

1. Push this folder to a GitHub repository.
2. In Render, create a new Web Service from that repository.
3. Use:
   - Build command: `pip install -r requirements.txt`
   - Start command: `uvicorn server:app --host 0.0.0.0 --port $PORT`
4. Add these environment variables:
   - `GEMINI_API_KEY`
   - `N8N_WEBHOOK_URL`
5. Deploy the service.

After deployment, Render will give you a public URL like:

`https://squarebits-assistant.onrender.com`

Use that URL in your portfolio.
