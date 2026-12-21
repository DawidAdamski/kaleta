// SPDX-License-Identifier: AGPL-3.0-or-later
import './style.css';
import { createWebHistory } from 'vue-router';
import { start } from './app';
import { createAppRouter } from './router';
import { screens } from './screens';

// The worker shows the offline page and keeps nothing else (src/kaleta/static/sw.js).
if ('serviceWorker' in navigator) void navigator.serviceWorker.register('/sw.js');

void start(createAppRouter(screens, createWebHistory('/')));
