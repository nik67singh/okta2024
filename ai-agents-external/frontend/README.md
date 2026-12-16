# Support Page Chat Widget

The chat widget will compile into javascript that can be added to any HTML site! To compile the widget into javascript, follow the steps below:

```
npm i
npm run build
```

The compiled script can be found in `frontend/dist/chat-widget.iife.js`. See Client.html to see how the script can be used. Note that you will need to provide the values for chatWidgetConfig:

```
{
	"backendEndpoint": "backend endpoint (for example: https://d2lx10kism26cg.cloudfront.net)",
}
```

An example of the auth token callback function is also provided in client.html.

## Dev mode

To make quick changes, we can run the project in dev mode. Make a copy of `.env.example` called `.env` and fill out all the values. Then, run `npm run dev`. This will serve the frontend in localhost:3000, and has hot reloading.

## Local mode

To simulate the salesforce environment locally, we can use the docker image defined in this folder. Use
```
frontend> docker build -f Dockerfile -t ai-agents-external-frontend .          
frontend> docker run --rm -p 8000:8000 --name ai-agents-external-frontend ai-agents-external-frontend
```
and check localhost:8000.

This local run will compile the code to a javascript script, and attach it to a vanilla html page.