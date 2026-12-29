let model

async function meshes() {
  const response = await fetch('/web/maju.mesh')
  if (!response.ok) throw Error(response.statusText)
  const bytes = await response.arrayBuffer(), view = new DataView(bytes), parts = []
  if (view.getUint32(0) !== 0x4d414a31) throw Error('Invalid MAJ1 header')
  for (let p = 4; p < bytes.byteLength;) {
    const joint = view.getUint8(p), color = Array.from(new Uint8Array(bytes,p+1,3), x => x/255)
    const n = view.getUint16(p+4,true), count = view.getUint16(p+6,true)*3
    p += 8
    const vertices = new Int16Array(bytes,p,3*n)
    p += vertices.byteLength
    const indices = new Uint16Array(bytes,p,count)
    p += indices.byteLength
    parts.push({joint,color,vertices,indices})
  }
  return parts
}

function renderer(gl, parts) {
  const program = gl.createProgram()
  function shader(kind, source) {
    const stage = gl.createShader(kind)
    gl.shaderSource(stage, '#version 300 es\n'+source)
    gl.compileShader(stage)
    if (!gl.getShaderParameter(stage,gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(stage))
    gl.attachShader(program,stage)
    gl.deleteShader(stage)
  }
  shader(gl.VERTEX_SHADER, `
    layout(location=0) in vec3 vertex;
    uniform mat3 basis, camera;
    uniform vec3 origin;
    uniform vec2 scale, shift;
    out vec3 position;
    void main() {
      position = camera * (origin + basis * (vertex * .01));
      gl_Position = vec4(position.xy * scale + shift, -position.z/4096., 1.);
    }`)
  shader(gl.FRAGMENT_SHADER, `
    precision highp float;
    in vec3 position;
    uniform vec3 color;
    out vec4 pixel;
    void main() {
      vec3 n = normalize(cross(dFdx(position), dFdy(position)));
      float key = max(0., dot(n,normalize(vec3(-.55,.85,.65))));
      float rim = max(0., dot(n,normalize(vec3(.9,.4,-.25))));
      float shine = pow(max(0., dot(n,normalize(vec3(-.3,.45,1.)))), 24.);
      vec3 shaded = color * (.61 + .62*key + .56*rim) + .15*shine;
      pixel = vec4(color.r > .98 ? color : shaded, 1.);
    }`)
  gl.linkProgram(program)
  if (!gl.getProgramParameter(program,gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(program))
  gl.useProgram(program)
  gl.enable(gl.DEPTH_TEST)
  const loc = name => gl.getUniformLocation(program,name)
  const camera = loc('camera'), basis = loc('basis'), origin = loc('origin'), color = loc('color'), scale = loc('scale'), shift = loc('shift')
  const buffers = parts.map(({joint,color,vertices,indices}) => {
    const vao = gl.createVertexArray()
    gl.bindVertexArray(vao)
    gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer())
    gl.bufferData(gl.ARRAY_BUFFER,vertices,gl.STATIC_DRAW)
    gl.vertexAttribPointer(0,3,gl.SHORT,false,0,0)
    gl.enableVertexAttribArray(0)
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,gl.createBuffer())
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,indices,gl.STATIC_DRAW)
    return {joint,color,vao,count:indices.length}
  })
  return ({frames,view,width,height,x,y,zoom}) => {
    const dpr = Math.min(3, Math.max(2, window.devicePixelRatio))
    const w = Math.round(width*dpr), h = Math.round(height*dpr)
    if (gl.canvas.width !== w || gl.canvas.height !== h) {
      gl.canvas.width = w
      gl.canvas.height = h
    }
    gl.viewport(0,0,w,h)
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT)
    gl.uniformMatrix3fv(camera,false,view)
    gl.uniform2f(scale,2*zoom/width,2*zoom/height)
    gl.uniform2f(shift,2*x/width-1,1-2*y/height)
    for (const part of buffers) {
      const frame = frames[part.joint]
      if (!frame) continue
      gl.uniform3fv(origin,frame[0])
      gl.uniformMatrix3fv(basis,false,frame.slice(1).flat())
      gl.uniform3fv(color,part.color)
      gl.bindVertexArray(part.vao)
      gl.drawElements(gl.TRIANGLES,part.count,gl.UNSIGNED_SHORT,0)
    }
  }
}

export function armView(canvas, redraw) {
  const gl = canvas.getContext('webgl2',{alpha:true, antialias:true})
  if (!gl) return () => false
  let render
  const setup = async () => {
    try {
      const parts = await (model ??= meshes())
      if (!canvas.isConnected) return
      render = renderer(gl,parts)
      redraw()
    } catch (error) {
      model = undefined
      console.warn(error)
    }
  }
  canvas.onwebglcontextlost = e => { e.preventDefault(); render = undefined; redraw() }
  canvas.onwebglcontextrestored = setup
  setup()
  return data => { render?.(data); return !!render && data.frames.length === 7 }
}
