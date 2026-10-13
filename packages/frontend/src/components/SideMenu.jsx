import { Link } from 'react-router-dom'
import './SideMenu.css'

const menuItems = [
  { label: 'Conversation', path: '/conversation' },
  { label: 'Options', path: '/options' },
  { label: 'Stats', path: '/stats' },
]

function SideMenu({ isOpen, onClose }) {
  return (
    <>
      <div className={`overlay ${isOpen ? 'show' : ''}`} onClick={onClose} />

      <nav className={`side-menu ${isOpen ? 'open' : ''}`}>
        <button type="button" onClick={onClose}>
          ✕ Close
        </button>

        {menuItems.map((item) => (
          <Link key={item.path} to={item.path} onClick={onClose}>
            {item.label}
          </Link>
        ))}
      </nav>
    </>
  )
}

export default SideMenu
