// import React from 'react'
// import ReactDOM from 'react-dom/client'
// import { MantineProvider, DirectionProvider, createTheme } from '@mantine/core'
// import '@mantine/core/styles.css'
// import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
// import { AuthProvider } from './auth/useAuth'
// import '@mantine/core/styles.css'
// import App from './App'

// const queryClient = new QueryClient()

// const theme = createTheme({
//   fontFamily: 'Vazirmatn, sans-serif',
//   headings: { fontFamily: 'Vazirmatn, sans-serif' },
// })

// ReactDOM.createRoot(document.getElementById('root')!).render(
//   <React.StrictMode>
//     <DirectionProvider>
//       <MantineProvider theme={theme}>
//         <QueryClientProvider client={queryClient}>
//           <AuthProvider>
//             <App />
//           </AuthProvider>
//         </QueryClientProvider>
//       </MantineProvider>
//     </DirectionProvider>
//   </React.StrictMode>,
// )

import React from 'react'
import ReactDOM from 'react-dom/client'
import { MantineProvider, DirectionProvider, createTheme } from '@mantine/core'
import '@mantine/core/styles.css'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { AuthProvider } from './auth/useAuth'
import { isAuthError } from './api/client'
import App from './App'

// A 401 or 403 answers the same on every retry, so fail at once and let the page
// react. Other failures keep TanStack Query's default of three retries.
const queryClient = new QueryClient({
  defaultOptions: {
    queries: { retry: (failureCount, error) => !isAuthError(error) && failureCount < 3 },
  },
})

const theme = createTheme({
  fontFamily: 'Vazirmatn, sans-serif',
  headings: { fontFamily: 'Vazirmatn, sans-serif', fontWeight: '700' },
  primaryColor: 'blue',
  defaultRadius: 'md',
  autoContrast: true,
  colors: {
    mint: ['#f0faf4', '#e0f4e8', '#c9ebd8', '#afe0c4', '#95d5b1', '#7dcca0', '#72c59b', '#51ad7e', '#338d61', '#216d49'],
    navy: ['#eef1f8', '#dae1f0', '#b5c3e1', '#8fa4d1', '#6c85bd', '#48639a', '#243a73', '#1f3264', '#192955', '#132044'],
    // Forest green #0B6623 (shade 6) is the accent of the reports module.
    forest: ['#e6f4ea', '#c9e6d0', '#a3d4b0', '#78bf8e', '#4aa86b', '#1f8a45', '#0b6623', '#0a5a1f', '#084c1a', '#063d15'],
  },
})

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <DirectionProvider>
      <MantineProvider theme={theme} defaultColorScheme="light">
        <QueryClientProvider client={queryClient}>
          <AuthProvider>
            <App />
          </AuthProvider>
        </QueryClientProvider>
      </MantineProvider>
    </DirectionProvider>
  </React.StrictMode>,
)

