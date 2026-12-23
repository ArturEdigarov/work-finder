"use client";

import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import {
  CanvasTexture,
  MathUtils,
  PCFShadowMap,
  SRGBColorSpace,
  type Group,
  type Mesh,
} from "three";

import { BARS, HEIGHT, STEPS, WIDTH } from "./sheets";

const SHEET_W = 2;
const SHEET_H = (SHEET_W * HEIGHT) / WIDTH;
const COVER_W = SHEET_W + 0.24;
const COVER_H = SHEET_H + 0.24;
const UNIT = SHEET_W / WIDTH; // canvas pixel → world unit
const BAR_DEPTH = 0.1;
const FOLDER = "#2442c9";
const FOLDER_INSIDE = "#1a32a0";
const { damp } = MathUtils;

type Pose = {
  x: number;
  y: number;
  z: number;
  rx: number;
  ry: number;
  rz: number;
};

/** Where sheet `index` belongs while `step` is shown. */
function sheetPose(index: number, step: number): Pose {
  if (index === step) {
    return { x: 0.1, y: 0.12, z: 1.75, rx: 0.1, ry: -0.16, rz: -0.02 };
  }
  if (index < step) {
    // Already explained: fanned out behind the folder's right edge.
    const back = step - index;
    return {
      x: 1.35 + back * 0.14,
      y: 0.35 - back * 0.1,
      z: 0.4 - back * 0.16,
      rx: 0,
      ry: -0.35,
      rz: -0.1 - back * 0.07,
    };
  }
  return {
    x: 0,
    y: 0,
    z: 0.05 + (STEPS.length - index) * 0.012,
    rx: 0,
    ry: 0,
    rz: 0,
  };
}

function Sheet({
  canvas,
  index,
  step,
}: {
  canvas: HTMLCanvasElement;
  index: number;
  step: number;
}) {
  const ref = useRef<Group>(null);
  const texture = useMemo(() => {
    const t = new CanvasTexture(canvas);
    t.colorSpace = SRGBColorSpace;
    t.anisotropy = 8;
    return t;
  }, [canvas]);
  useEffect(() => () => texture.dispose(), [texture]);

  useFrame((_, delta) => {
    const sheet = ref.current;
    if (!sheet) return;
    const pose = sheetPose(index, step);
    const dt = Math.min(delta, 0.05); // no jump after a background tab wakes up
    sheet.position.x = damp(sheet.position.x, pose.x, 4, dt);
    sheet.position.y = damp(sheet.position.y, pose.y, 4, dt);
    sheet.position.z = damp(sheet.position.z, pose.z, 5, dt);
    sheet.rotation.x = damp(sheet.rotation.x, pose.rx, 4, dt);
    sheet.rotation.y = damp(sheet.rotation.y, pose.ry, 4, dt);
    sheet.rotation.z = damp(sheet.rotation.z, pose.rz, 4, dt);
  });

  return (
    <group ref={ref} position={[0, 0, 0.05 + (STEPS.length - index) * 0.012]}>
      <mesh castShadow receiveShadow>
        <boxGeometry args={[SHEET_W, SHEET_H, 0.006]} />
        <meshStandardMaterial color="#ffffff" roughness={0.9} />
      </mesh>
      <mesh position-z={0.0045} receiveShadow>
        <planeGeometry args={[SHEET_W, SHEET_H]} />
        <meshStandardMaterial map={texture} roughness={0.9} />
      </mesh>
      {STEPS[index] === "stats" && <Bars raised={index === step} />}
    </group>
  );
}

/** The funnel grows out of the paper. */
function Bars({ raised }: { raised: boolean }) {
  const refs = useRef<(Mesh | null)[]>([]);
  useFrame((_, delta) => {
    refs.current.forEach((mesh, i) => {
      if (!mesh) return;
      const speed = 3.2 - i * 0.45; // one after another
      const dt = Math.min(delta, 0.05);
      mesh.scale.x = damp(mesh.scale.x, raised ? 1 : 0.001, speed, dt);
      const left = (BARS[i].x - WIDTH / 2) * UNIT;
      mesh.position.x = left + (BARS[i].width * UNIT * mesh.scale.x) / 2;
    });
  });
  return BARS.map((bar, i) => (
    <mesh
      key={bar.y}
      ref={(mesh) => {
        refs.current[i] = mesh;
      }}
      castShadow
      scale-x={0.001}
      position={[
        0,
        (HEIGHT / 2 - bar.y - bar.height / 2) * UNIT,
        BAR_DEPTH / 2 + 0.006,
      ]}
    >
      <boxGeometry args={[bar.width * UNIT, bar.height * UNIT, BAR_DEPTH]} />
      <meshStandardMaterial color={FOLDER} roughness={0.45} />
    </mesh>
  ));
}

function Folder({
  sheets,
  step,
}: {
  sheets: HTMLCanvasElement[];
  step: number;
}) {
  const cover = useRef<Group>(null);
  const all = useRef<Group>(null);
  const { viewport, size } = useThree();
  // Wide screens: the text sits on the right, so the folder moves to the left part.
  const wide = size.width >= 900;
  const width = wide ? viewport.width * 0.6 : viewport.width;
  const scale = Math.min(0.8, width / 7.4, viewport.height / 4.3);
  const x = wide ? -viewport.width * 0.16 : width * 0.13;

  useFrame(({ pointer }, delta) => {
    const dt = Math.min(delta, 0.05);
    if (cover.current) {
      cover.current.rotation.y = damp(cover.current.rotation.y, -2.8, 2.2, dt);
    }
    if (all.current) {
      all.current.rotation.y = damp(
        all.current.rotation.y,
        0.12 + pointer.x * 0.16,
        3,
        dt,
      );
      all.current.rotation.x = damp(
        all.current.rotation.x,
        -0.22 - pointer.y * 0.1,
        3,
        dt,
      );
    }
  });

  return (
    <group ref={all} scale={scale} position-x={x} rotation={[-0.5, 0.5, 0]}>
      <mesh receiveShadow castShadow>
        <boxGeometry args={[COVER_W, COVER_H, 0.05]} />
        <meshStandardMaterial color={FOLDER_INSIDE} roughness={0.7} />
      </mesh>
      {/* Register tab, as in the wordmark */}
      <mesh position={[-COVER_W / 2 + 0.5, COVER_H / 2 + 0.1, 0]} castShadow>
        <boxGeometry args={[0.8, 0.24, 0.05]} />
        <meshStandardMaterial color={FOLDER_INSIDE} roughness={0.7} />
      </mesh>
      {sheets.map((canvas, i) => (
        <Sheet key={STEPS[i]} canvas={canvas} index={i} step={step} />
      ))}
      {/* The front cover turns around its left edge. */}
      <group ref={cover} position={[-COVER_W / 2, 0, 0.13]}>
        <mesh position-x={COVER_W / 2} castShadow receiveShadow>
          <boxGeometry args={[COVER_W, COVER_H, 0.04]} />
          <meshStandardMaterial color={FOLDER} roughness={0.55} />
        </mesh>
        <mesh position={[COVER_W / 2, 0.7, 0.025]}>
          <planeGeometry args={[1.3, 0.55]} />
          <meshStandardMaterial color="#ffffff" roughness={0.9} />
        </mesh>
      </group>
    </group>
  );
}

export default function Scene(props: {
  sheets: HTMLCanvasElement[];
  step: number;
}) {
  return (
    <Canvas
      flat
      shadows={{ type: PCFShadowMap }}
      dpr={[1, 2]}
      camera={{ position: [0, 0, 7.4], fov: 34 }}
      gl={{ antialias: true, alpha: true }}
      aria-hidden="true"
    >
      <ambientLight intensity={2.3} />
      <directionalLight
        position={[-0.8, 1.6, 7]}
        intensity={1.3}
        castShadow
        shadow-intensity={0.45}
        shadow-radius={7}
        shadow-mapSize={[1024, 1024]}
        shadow-camera-left={-4}
        shadow-camera-right={4}
        shadow-camera-top={4}
        shadow-camera-bottom={-4}
        shadow-bias={-0.0005}
        shadow-normalBias={0.02}
      />
      <Folder {...props} />
    </Canvas>
  );
}
