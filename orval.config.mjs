import path from 'node:path';
import { fileURLToPath } from 'node:url';
const root = path.dirname(fileURLToPath(import.meta.url));
const titleTransformer = (config) => {
  config.info ??= {};
  config.info.title = 'Api';
  return config;
};
export default {
  'api-client-react': {
    input: { target: path.join(root, 'openapi/omskdelivery.yaml'), override: { transformer: titleTransformer } },
    output: {
      workspace: path.join(root, 'lib/api-client-react/src'),
      target: 'generated',
      client: 'react-query',
      mode: 'split',
      baseUrl: '/api',
      clean: true,
      prettier: true,
      override: {
        query: { version: 5 },
        fetch: { includeHttpResponseReturnType: false },
        mutator: { path: path.join(root, 'lib/api-client-react/src/custom-fetch.ts'), name: 'customFetch' }
      }
    }
  }
};
