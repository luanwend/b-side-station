import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import Avatar from './Avatar.jsx'

describe('Avatar', () => {
  it('falls back to the username initial', () => {
    render(<Avatar user={{ username: 'luan', avatar_url: null }} />)
    expect(screen.getByText('L')).toBeInTheDocument()
  })

  it('renders the uploaded profile picture', () => {
    render(<Avatar user={{ username: 'luan', avatar_url: '/api/avatars/a.webp' }} />)
    expect(screen.getByRole('img')).toHaveAttribute('src', '/api/avatars/a.webp')
  })
})
