import { FC } from 'react';

export namespace SlackLogo {
  export interface Props {
    size?: number;
  }
}

export const SlackLogo: FC<SlackLogo.Props> = ({ size = 76 }) => (
  <svg
    width={size}
    height={size}
    viewBox="0 0 75.775 75.775"
    fill="none"
    xmlns="http://www.w3.org/2000/svg"
    aria-hidden="true"
  >
    <rect
      x="39.56"
      y="59.68"
      width="15.758"
      height="16.094"
      rx="8.047"
      fill="#ECB22E"
    />
    <rect
      x="39.56"
      y="39.56"
      width="36.211"
      height="15.758"
      rx="8.382"
      fill="#ECB22E"
    />
    <rect
      x="0"
      y="39.56"
      width="16.094"
      height="15.758"
      rx="8.047"
      fill="#E01E5A"
    />
    <rect
      x="20.45"
      y="39.56"
      width="15.758"
      height="36.211"
      rx="8.382"
      fill="#E01E5A"
    />
    <rect
      x="59.68"
      y="20.79"
      width="16.094"
      height="15.758"
      rx="8.047"
      fill="#2EB67D"
    />
    <rect
      x="39.56"
      y="0"
      width="15.758"
      height="36.546"
      rx="8.382"
      fill="#2EB67D"
    />
    <rect
      x="20.45"
      y="0"
      width="15.758"
      height="16.094"
      rx="8.047"
      fill="#36C5F0"
    />
    <rect
      x="0"
      y="20.79"
      width="36.211"
      height="15.758"
      rx="8.382"
      fill="#36C5F0"
    />
  </svg>
);
