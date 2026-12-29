import { Component, type ReactNode } from "react";

// Some devices expose WebGL2 but refuse context creation. Check once, before
// mounting React Three Fiber, and release the temporary context immediately.
function checkWebGL2(): boolean {
  try {
    const gl = document.createElement("canvas").getContext("webgl2");
    if (!gl || gl.isContextLost()) return false;
    gl.getExtension("WEBGL_lose_context")?.loseContext();
    return true;
  } catch {
    return false;
  }
}

export const hasWebGL2 = checkWebGL2();

// A driver can still fail while creating the actual scene. Keep that failure
// local so the stage buttons, evidence, and session remain usable.
export class OptionalScene extends Component<{
  children: ReactNode;
  onFailure?: () => void;
}> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  componentDidCatch() {
    this.props.onFailure?.();
  }
  render() {
    return hasWebGL2 && !this.state.failed ? this.props.children : null;
  }
}
