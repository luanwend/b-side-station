export default function Avatar({ user, size = "sm", className = "" }) {
  const classes = `avatar avatar-${size}${className ? ` ${className}` : ""}`;
  return user?.avatar_url ? (
    <img className={classes} src={user.avatar_url} alt={`${user.username}'s profile`} />
  ) : (
    <span className={classes} aria-label={`${user?.username ?? "User"}'s profile`}>
      {user?.username?.[0]?.toUpperCase() ?? "?"}
    </span>
  );
}
