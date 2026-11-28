import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import LoadMore from './LoadMore.jsx'

describe('LoadMore', () => {
  it('only appears when another page exists', () => {
    const onClick = vi.fn()
    const { rerender } = render(<LoadMore pagination={{ has_more: false }} onClick={onClick} />)
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
    rerender(<LoadMore pagination={{ has_more: true }} onClick={onClick} />)
    fireEvent.click(screen.getByRole('button', { name: 'Load more' }))
    expect(onClick).toHaveBeenCalledOnce()
  })
})
