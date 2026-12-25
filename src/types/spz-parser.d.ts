declare module 'playcanvas/scripts/esm/parsers/spz-parser.mjs' {
  import type { AppBase, ResourceHandler } from 'playcanvas';

  export class SpzParser {
    constructor(app: AppBase);
    canParse(context: { ext?: string; url?: string }): boolean;
    load(
      url: string | { load: string; original: string },
      callback: (err: unknown, resource: unknown) => void,
      asset: { once: (event: string, fn: () => void) => void; file?: { url?: string; filename?: string } }
    ): void;
  }

  export const GSplatSpzResource: unknown;
}
