import { AnimatePresence, motion } from 'framer-motion'
import { Header } from './components/Header'
import { useRoute } from './lib/hash'
import { Chamber } from './screens/Chamber'
import { Lab } from './screens/Lab'
import { Ghost } from './screens/Ghost'
import { RepairConsole } from './screens/RepairConsole'
import { ReportScreen } from './screens/ReportScreen'

export function App() {
  const [route, go] = useRoute()
  return (
    <div className="scanlines min-h-screen">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:bg-bg focus:text-amber focus:p-2">Skip to content</a>
      <Header route={route} onNav={go} />
      <main id="main" className="max-w-[1500px] mx-auto px-4 py-4">
        <AnimatePresence mode="wait">
          <motion.div key={route} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.18 }}>
            {route === 'chamber' && <Chamber />}
            {route === 'lab' && <Lab />}
            {route === 'ghost' && <Ghost />}
            {route === 'repair' && <RepairConsole />}
            {route === 'report' && <ReportScreen />}
          </motion.div>
        </AnimatePresence>
      </main>
    </div>
  )
}
