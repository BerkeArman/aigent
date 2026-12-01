from __future__ import annotations

from app.schemas.state import FrameworkLock


def _fastapi_boilerplate(architecture_pattern: str) -> dict[str, str]:
    return {
        "src/__init__.py": f'"""AIGENT FastAPI Service ({architecture_pattern})."""\n',
        "src/domain/__init__.py": '"""Domain entities and Pydantic schemas."""\n',
        "src/services/__init__.py": '"""Application business logic and services."""\n',
        "src/routers/__init__.py": '"""FastAPI APIRouter modules."""\n',
        "src/routers/health.py": (
            "from typing import Any, Dict, List, Optional\n"
            "from fastapi import APIRouter\n\n"
            "health_router = APIRouter()\n\n\n"
            '@health_router.get("/health")\n'
            "def health_check() -> Dict[str, str]:\n"
            '    return {"status": "ok", "architecture": '
            f'"{architecture_pattern}"}}\n'
        ),
        "src/main.py": (
            f'"""FastAPI entrypoint enforcing {architecture_pattern}."""\n'
            "from fastapi import FastAPI\n"
            "from src.routers.health import health_router\n\n"
            'app = FastAPI(title="AIGENT Service")\n'
            "app.include_router(health_router)\n"
        ),
        "tests/__init__.py": "",
        "tests/test_health.py": (
            "from fastapi.testclient import TestClient\n"
            "from src.main import app\n\n"
            "client = TestClient(app)\n\n\n"
            "def test_health_check() -> None:\n"
            '    response = client.get("/health")\n'
            "    assert response.status_code == 200\n"
            '    assert response.json()["status"] == "ok"\n'
        ),
    }


def _nextjs_boilerplate(architecture_pattern: str) -> dict[str, str]:
    return {
        "package.json": (
            "{\n"
            '  "name": "aigent-nextjs-service",\n'
            '  "private": true,\n'
            '  "version": "0.1.0",\n'
            '  "scripts": {\n'
            '    "dev": "next dev",\n'
            '    "build": "next build",\n'
            '    "start": "next start",\n'
            '    "lint": "next lint"\n'
            "  },\n"
            '  "dependencies": {\n'
            '    "next": "^15.0.0",\n'
            '    "react": "^19.0.0",\n'
            '    "react-dom": "^19.0.0"\n'
            "  },\n"
            '  "devDependencies": {\n'
            '    "@types/node": "^22.0.0",\n'
            '    "@types/react": "^19.0.0",\n'
            '    "@types/react-dom": "^19.0.0",\n'
            '    "autoprefixer": "^10.4.20",\n'
            '    "postcss": "^8.4.47",\n'
            '    "tailwindcss": "^3.4.14",\n'
            '    "typescript": "^5.6.3"\n'
            "  }\n"
            "}\n"
        ),
        "tsconfig.json": (
            "{\n"
            '  "compilerOptions": {\n'
            '    "target": "ES2017",\n'
            '    "lib": ["dom", "dom.iterable", "esnext"],\n'
            '    "allowJs": true,\n'
            '    "skipLibCheck": true,\n'
            '    "strict": true,\n'
            '    "noEmit": true,\n'
            '    "esModuleInterop": true,\n'
            '    "module": "esnext",\n'
            '    "moduleResolution": "bundler",\n'
            '    "resolveJsonModule": true,\n'
            '    "isolatedModules": true,\n'
            '    "jsx": "preserve",\n'
            '    "incremental": true,\n'
            '    "plugins": [{ "name": "next" }],\n'
            '    "paths": {\n'
            '      "@/*": ["./src/*"]\n'
            "    }\n"
            "  },\n"
            '  "include": ["next-env.d.ts", "**/*.ts", "**/*.tsx", ".next/types/**/*.ts"],\n'
            '  "exclude": ["node_modules"]\n'
            "}\n"
        ),
        "next.config.mjs": (
            f"// Next.js App Router config ({architecture_pattern})\n"
            "/** @type {import('next').NextConfig} */\n"
            "const nextConfig = {\n"
            "  reactStrictMode: true,\n"
            "};\n\n"
            "export default nextConfig;\n"
        ),
        "postcss.config.mjs": (
            "/** @type {import('postcss-load-config').Config} */\n"
            "const config = {\n"
            "  plugins: {\n"
            "    tailwindcss: {},\n"
            "    autoprefixer: {},\n"
            "  },\n"
            "};\n\n"
            "export default config;\n"
        ),
        "tailwind.config.ts": (
            'import type { Config } from "tailwindcss";\n\n'
            "const config: Config = {\n"
            "  content: [\n"
            '    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",\n'
            '    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",\n'
            "  ],\n"
            "  theme: {\n"
            "    extend: {},\n"
            "  },\n"
            "  plugins: [],\n"
            "};\n\n"
            "export default config;\n"
        ),
        "src/app/globals.css": (
            "@tailwind base;\n"
            "@tailwind components;\n"
            "@tailwind utilities;\n"
        ),
        "src/app/layout.tsx": (
            f"// Next.js RootLayout ({architecture_pattern})\n"
            'import type { Metadata } from "next";\n'
            'import "./globals.css";\n\n'
            "export const metadata: Metadata = {\n"
            '  title: "AIGENT Next.js App",\n'
            '  description: "Generated by AIGENT local multi-agent studio",\n'
            "};\n\n"
            "export default function RootLayout({\n"
            "  children,\n"
            "}: Readonly<{\n"
            "  children: React.ReactNode;\n"
            "}>) {\n"
            "  return (\n"
            '    <html lang="en">\n'
            '      <body className="antialiased bg-slate-950 text-slate-100">{children}</body>\n'
            "    </html>\n"
            "  );\n"
            "}\n"
        ),
        "src/app/page.tsx": (
            f"// Next.js App Router Home Page ({architecture_pattern})\n"
            "export default function HomePage() {\n"
            "  return (\n"
            '    <main className="min-h-screen flex items-center justify-center p-8">\n'
            '      <h1 className="text-3xl font-bold">AIGENT Next.js Service</h1>\n'
            "    </main>\n"
            "  );\n"
            "}\n"
        ),
        "src/components/.gitkeep": "",
    }


def _springboot_boilerplate(architecture_pattern: str) -> dict[str, str]:
    return {
        "src/main/java/com/aigent/Application.java": (
            f"// Spring Boot Starter ({architecture_pattern})\n"
            "package com.aigent;\n\n"
            "public class Application {\n"
            "    public static void main(String[] args) {}\n"
            "}\n"
        ),
    }


def _express_boilerplate(architecture_pattern: str) -> dict[str, str]:
    return {
        "package.json": (
            "{\n"
            '  "name": "aigent-express-service",\n'
            '  "private": true,\n'
            '  "version": "0.1.0"\n'
            "}\n"
        ),
        "src/server.js": (
            f"// Express Starter ({architecture_pattern})\n"
            "const express = require('express');\n"
            "const app = express();\n"
            "app.use(express.json());\n"
            "app.get('/health', (_req, res) => res.json({ status: 'ok' }));\n"
            "module.exports = app;\n"
        ),
    }


def get_boilerplate(
    framework_or_lock: FrameworkLock | str,
    architecture_pattern: str = "Clean Architecture",
) -> dict[str, str]:
    """Return a clean copy of starter boilerplate files for the locked framework."""
    if isinstance(framework_or_lock, FrameworkLock):
        target_framework = framework_or_lock.target_framework
        architecture_pattern = framework_or_lock.architecture_pattern
    else:
        target_framework = framework_or_lock

    builders = {
        "FastAPI": _fastapi_boilerplate,
        "Next.js": _nextjs_boilerplate,
        "Spring Boot": _springboot_boilerplate,
        "Express": _express_boilerplate,
    }
    if target_framework not in builders:
        raise ValueError(f"Unsupported framework lock: {target_framework!r}")

    return dict(builders[target_framework](architecture_pattern))


def format_boilerplate_context(boilerplate: dict[str, str]) -> str:
    """Format starter boilerplate files for LLM prompt context."""
    sections: list[str] = []
    for rel_path, content in sorted(boilerplate.items()):
        sections.append(f"--- FILE: {rel_path} ---\n{content.rstrip()}\n")
    return "\n".join(sections)
