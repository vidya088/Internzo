const THREE_MODULE_URL = "https://cdn.jsdelivr.net/npm/three@0.172.0/build/three.module.js";

export async function initializeHeroScene() {
    const host = document.getElementById("hero-scene");
    if (!host || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    let THREE;
    try {
        THREE = await import(THREE_MODULE_URL);
    } catch (error) {
        host.classList.add("hero-scene-fallback");
        console.warn("The 3D hero could not load; using the static visual fallback.", error);
        return;
    }

    let renderer;
    try {
        renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true, powerPreference: "low-power" });
    } catch (error) {
        host.classList.add("hero-scene-fallback");
        console.warn("WebGL is unavailable; using the static hero visual.", error);
        return;
    }

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(34, 1, 0.1, 100);
    camera.position.set(0, 0, 8);

    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
    renderer.setClearColor(0x000000, 0);
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    host.appendChild(renderer.domElement);
    host.classList.add("hero-scene-ready");

    scene.add(new THREE.AmbientLight(0xffe6ad, 1.35));
    const keyLight = new THREE.PointLight(0xffd477, 42, 22);
    keyLight.position.set(3.2, 3.5, 5);
    scene.add(keyLight);
    const rimLight = new THREE.PointLight(0x9b6e2b, 28, 20);
    rimLight.position.set(-4, -2, 2);
    scene.add(rimLight);

    const sculpture = new THREE.Group();
    const gold = new THREE.MeshPhysicalMaterial({
        color: 0xc9a24b,
        metalness: 0.88,
        roughness: 0.22,
        clearcoat: 0.9,
        clearcoatRoughness: 0.18,
    });
    const knot = new THREE.Mesh(new THREE.TorusKnotGeometry(1.1, 0.22, 180, 24, 2, 3), gold);
    knot.rotation.set(0.35, 0.4, -0.2);
    sculpture.add(knot);

    const coreMaterial = new THREE.MeshPhysicalMaterial({
        color: 0xe5c779,
        metalness: 0.82,
        roughness: 0.16,
        emissive: 0x4d3511,
        emissiveIntensity: 0.35,
    });
    const core = new THREE.Mesh(new THREE.IcosahedronGeometry(0.42, 1), coreMaterial);
    sculpture.add(core);
    scene.add(sculpture);

    const orbitGroup = new THREE.Group();
    [1.65, 1.9, 2.15].forEach((radius, index) => {
        const orbit = new THREE.Mesh(
            new THREE.TorusGeometry(radius, 0.008, 6, 160),
            new THREE.MeshBasicMaterial({ color: index === 1 ? 0xe5c779 : 0x9b7335, transparent: true, opacity: 0.7 })
        );
        orbit.rotation.set(0.65 + index * 0.34, 0.2 + index * 0.42, index * 0.7);
        orbitGroup.add(orbit);
    });
    scene.add(orbitGroup);

    const shapes = [
        new THREE.OctahedronGeometry(0.13),
        new THREE.IcosahedronGeometry(0.12, 0),
        new THREE.TetrahedronGeometry(0.14),
    ];
    const floaters = new THREE.Group();
    for (let index = 0; index < 15; index += 1) {
        const material = gold.clone();
        material.roughness = 0.3 + Math.random() * 0.25;
        const object = new THREE.Mesh(shapes[index % shapes.length], material);
        object.position.set((Math.random() - 0.5) * 6.8, (Math.random() - 0.5) * 4.7, (Math.random() - 0.5) * 2);
        object.userData.phase = Math.random() * Math.PI * 2;
        object.userData.speed = 0.25 + Math.random() * 0.4;
        object.userData.baseY = object.position.y;
        floaters.add(object);
    }
    scene.add(floaters);

    const particlePositions = new Float32Array(420 * 3);
    for (let index = 0; index < particlePositions.length; index += 3) {
        particlePositions[index] = (Math.random() - 0.5) * 10;
        particlePositions[index + 1] = (Math.random() - 0.5) * 6;
        particlePositions[index + 2] = (Math.random() - 0.5) * 5 - 1;
    }
    const particleGeometry = new THREE.BufferGeometry();
    particleGeometry.setAttribute("position", new THREE.BufferAttribute(particlePositions, 3));
    const particles = new THREE.Points(
        particleGeometry,
        new THREE.PointsMaterial({ color: 0xe5c779, size: 0.018, transparent: true, opacity: 0.75, sizeAttenuation: true })
    );
    scene.add(particles);

    const pointer = { x: 0, y: 0 };
    const target = { x: 0, y: 0 };
    host.addEventListener("pointermove", (event) => {
        const bounds = host.getBoundingClientRect();
        pointer.x = ((event.clientX - bounds.left) / bounds.width - 0.5) * 0.7;
        pointer.y = ((event.clientY - bounds.top) / bounds.height - 0.5) * 0.45;
    }, { passive: true });
    host.addEventListener("pointerleave", () => {
        pointer.x = 0;
        pointer.y = 0;
    }, { passive: true });

    const resize = () => {
        const width = Math.max(host.clientWidth, 1);
        const height = Math.max(host.clientHeight, 1);
        camera.aspect = width / height;
        camera.position.z = width < 640 ? 9.5 : 8;
        camera.updateProjectionMatrix();
        renderer.setSize(width, height, false);
    };
    const resizeObserver = typeof ResizeObserver === "function" ? new ResizeObserver(resize) : null;
    if (resizeObserver) resizeObserver.observe(host);
    else window.addEventListener("resize", resize, { passive: true });
    resize();

    let visible = true;
    const visibilityObserver = typeof IntersectionObserver === "function"
        ? new IntersectionObserver(([entry]) => {
            visible = entry.isIntersecting;
        })
        : null;
    if (visibilityObserver) visibilityObserver.observe(host);

    const clock = new THREE.Clock();
    renderer.setAnimationLoop(() => {
        if (!visible || document.hidden) return;
        const time = clock.getElapsedTime();
        target.x += (pointer.y - target.x) * 0.025;
        target.y += (pointer.x - target.y) * 0.025;
        sculpture.rotation.x = target.x + Math.sin(time * 0.18) * 0.08;
        sculpture.rotation.y = target.y + time * 0.12;
        orbitGroup.rotation.y = -time * 0.045;
        orbitGroup.rotation.x = Math.sin(time * 0.16) * 0.08;
        floaters.children.forEach((object) => {
            object.position.y = object.userData.baseY
                + Math.sin(time * object.userData.speed + object.userData.phase) * 0.08;
            object.rotation.x += 0.0015;
            object.rotation.y += 0.001;
        });
        particles.rotation.y = Math.sin(time * 0.06) * 0.04;
        renderer.render(scene, camera);
    });

    window.addEventListener("pagehide", () => {
        if (visibilityObserver) visibilityObserver.disconnect();
        if (resizeObserver) resizeObserver.disconnect();
        else window.removeEventListener("resize", resize);
        renderer.setAnimationLoop(null);
        renderer.dispose();
    }, { once: true });
}
